"""Керування Mibot з Mac. Команди виконуються по черзі:
  balance-off      режим окремих моторів, баланс вимкнено (02 05 01 01)
  balance-on       назад у заводський режим балансу (02 05 01 00)
  stop             стоп
  drive X Y S      джойстик 02 02 00: X газ, Y поворот (0..255, 128 = центр), S секунд, кадр кожні 0,1 с
  motor ID SP ANG  крутнути мотор ID (1/2) на ANG градусів; знак SP = напрям, менше |SP| = швидше
  wait S           слухати S секунд
  vol N            гучність 0..15, блок її запам'ятовує (з заводу 0)
  sound ID S       звук ID (0x19 гарчання, 0x1D дзвоник) і пауза S с, програмою в блоці; баланс лишається
  raw B1:B2:B3:..  будь-який кадр у hex, наприклад raw 01:01:00 (connect); 05 і 06 так само заборонені
Кадри 55 05 і 55 06 заблоковано: самостійний старт моторів і затирання калібрування.
"""
import asyncio
import sys
import time

from bleak import BleakClient, BleakScanner

SVC = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WR = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
RD = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


def frame(b1, b2, b3=0, data=()):
    if b1 in (5, 6):
        raise ValueError("заборонений кадр")
    f = bytearray(20)
    f[0:4] = bytes([0x55, b1, b2, b3])
    for i, v in enumerate(data):
        f[4 + i] = v & 0xFF
    x = 0
    for v in f[:18]:
        x ^= v
    f[18], f[19] = x, 0xAA
    return bytes(f)


STOP = frame(2, 2, 0, [0x80, 0x80, 0x80])


def sound_program(sid, sec):
    """Програма в блоці: звук sid і пауза sec. Режим 00 лишає баланс (режим 01 його скидає)."""
    d = max(1, min(255, round(sec * 10)))
    body = [
        frame(2, 7, 0, [0xA1, 0x00] + [0] * 11 + [1]),
        frame(2, 7, 0, [0x2A, 0, 1, 0x0F, sid] + [0] * 8 + [2]),
        frame(2, 7, 0, [0xA4, 1, 0, d, 0, 0, 0, 0, 0, 0, 0, 2, 0, 3]),
        frame(2, 7, 0, [0xA2, 0] + [0] * 11 + [3]),
    ]
    n = len(body)
    out = [frame(1, 5, 0, [0x0C]), frame(1, 3, 0, [1, 2, 7, 1, 0, 0, 0, n])]
    out += body
    out += [frame(1, 3, 1, [1, 2, 7, 1, 0, 0, 0, n]),
            frame(1, 3, 0, [1, 2, 8, 1, 0, 0, 0, 0]),
            frame(1, 3, 1, [1, 2, 8, 1, 0, 0, 0, 0])]
    return out


def parse(args):
    """Розібрати все до підключення, щоб помилка не застала мотори на ходу."""
    out, it = [], iter(args)
    for a in it:
        if a == "balance-off":
            out.append((a, frame(2, 5, 1, [1]), 1.5))
        elif a == "balance-on":
            out.append((a, frame(2, 5, 1, [0]), 1.5))
        elif a == "stop":
            out.append((a, STOP, 0.3))
        elif a == "motor":
            mid, sp, ang = int(next(it)), int(next(it)), int(next(it))
            if mid not in (1, 2) or not 1 <= abs(sp) <= 100 or not 0 < ang <= 720:
                raise ValueError("motor: ID 1/2, SP ±1..100, ANG 1..720")
            out.append((f"{a} {mid} {sp} {ang}", frame(2, 2, 4, [mid, sp, ang >> 8, ang]), 0.3))
        elif a == "drive":
            x, y, sec = int(next(it)), int(next(it)), float(next(it))
            if not (0 <= x <= 255 and 0 <= y <= 255 and 0 < sec <= 3):
                raise ValueError("drive: X/Y 0..255, S до 3 с")
            for _ in range(max(1, int(sec * 10))):
                out.append((f"{a} {x} {y}", frame(2, 2, 0, [x, 0, y, 0]), 0.1))
        elif a == "vol":
            v = int(next(it))
            if not 0 <= v <= 15:
                raise ValueError("vol: 0..15")
            out.append((f"vol {v}", frame(2, 3, 0, [v]), 0.3))
        elif a == "sound":
            sid, sec = int(next(it), 0), float(next(it))
            if not (0 <= sid <= 255 and 0 < sec <= 25):
                raise ValueError("sound: ID 0..255 (можна 0x19), S до 25 с")
            for f in sound_program(sid, sec):
                out.append((f"sound {sid:#04x}", f, 0.15))
            out.append(("wait", None, sec))
            out.append(("balance-on", frame(2, 5, 1, [0]), 0.3))
        elif a == "raw":
            hexes = next(it).split(":")
            vals = [int(h, 16) for h in hexes]
            if len(vals) < 3 or len(vals) > 17:
                raise ValueError("raw: B1:B2:B3[:дані] у hex")
            out.append((f"raw {':'.join(hexes)}", frame(vals[0], vals[1], vals[2], vals[3:]), 0.3))
        elif a == "wait":
            out.append((a, None, float(next(it))))
        else:
            raise ValueError(f"невідома команда: {a}")
    return out


async def main(steps):
    def match(d, adv):
        return "mibot" in (adv.local_name or d.name or "").lower() or SVC in adv.service_uuids

    dev = await BleakScanner.find_device_by_filter(match, timeout=30)
    if not dev:
        sys.exit("Mibot не знайдено")
    t0 = time.time()

    def rx(_, data):
        b = bytes(data)
        if b[1:3] != b"\x01\x02":
            print(f"{time.time() - t0:5.1f} RX {b.hex(' ')}", flush=True)

    async with BleakClient(dev, timeout=20) as c:
        print("CONNECTED", flush=True)
        await c.start_notify(RD, rx)
        try:
            await c.write_gatt_char(WR, bytes([0x57, 1, 2, 0xAA]), response=True)
            await asyncio.sleep(0.5)
            for label, data, pause in steps:
                if data:
                    print(f"{time.time() - t0:5.1f} TX {label}: {data.hex(' ')}", flush=True)
                    await c.write_gatt_char(WR, data, response=True)
                await asyncio.sleep(pause)
        finally:
            if c.is_connected:
                await c.write_gatt_char(WR, STOP, response=True)
                await asyncio.sleep(0.3)
    print("DISCONNECTED")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(parse(sys.argv[1:])))
