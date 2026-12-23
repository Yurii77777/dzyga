"""Постійне з'єднання з Mibot: підключається один раз і слухає команди на 127.0.0.1:8765.

Запуск (у фоні):   uv run --no-project --with bleak python scripts/mibotd.py
Команда:           echo "drive 144 128 1" | nc 127.0.0.1 8765
Синтаксис команд той самий, що в mibot.py (drive, stop, motor, wait, balance-on/off);
stop обриває команду, яка ще їде;
live X Y = їхати й міняти кермо на ходу без зупинок. Слати частіше ніж раз на 0,35 с: замовкли = STOP;
кілька команд в одному рядку виконуються по черзі. Відповідь: "ok <мс>" або "err <текст>".
Окремі команди:    ping (стан з'єднання), rx (останній кадр кожного типу від блока), quit (STOP, відключитися і вийти).
Після кожної команди і при будь-якій помилці йде STOP. Якщо зв'язок упав, наступна команда
спершу перепідключається. Кадри 55 05 і 55 06 блокує frame() з mibot.py.
"""
import asyncio
import sys
import time

from bleak import BleakClient, BleakScanner

from mibot import frame, RD, STOP, SVC, WR, parse

HOST, PORT = "127.0.0.1", 8765


class Bot:
    def __init__(self):
        self.c = None
        self.lock = asyncio.Lock()
        self.job = None  # команда, яка зараз їде: stop її обриває
        self.deaf = 0.0
        self.live = (128, 128, 0.0)  # X, Y, коли прийшли
        self.t0 = time.time()
        self.last = {}  # останній кадр кожного типу, ключ = байти 1..4

    def rx(self, _, data):
        b = bytes(data)
        if b[1:4] == b"\x01\x02\x00":  # пульс, шумить кожні 0,2 с
            return
        self.last[b[1:5].hex()] = (time.time(), b)
        print(f"{time.time() - self.t0:7.2f} RX {b.hex(' ')}", flush=True)

    async def connect(self):
        if self.c and self.c.is_connected:
            return

        def match(d, adv):
            return "mibot" in (adv.local_name or d.name or "").lower() or SVC in adv.service_uuids

        dev = await BleakScanner.find_device_by_filter(match, timeout=10)
        if not dev:
            raise RuntimeError("Mibot не знайдено")
        self.c = BleakClient(dev, timeout=20, disconnected_callback=lambda _: print("DISCONNECTED", flush=True))
        await self.c.connect()
        await self.c.start_notify(RD, self.rx)
        await self.c.write_gatt_char(WR, bytes([0x57, 1, 2, 0xAA]), response=True)
        await asyncio.sleep(0.5)
        print("CONNECTED", flush=True)

    async def stop(self):
        if self.c and self.c.is_connected:
            await self.c.write_gatt_char(WR, STOP, response=True)

    async def run(self, steps):
        await self.connect()
        try:
            for label, data, pause in steps:
                if data:
                    print(f"{time.time() - self.t0:7.2f} TX {label}", flush=True)
                    await self.c.write_gatt_char(WR, data, response=False)
                await asyncio.sleep(pause)
        finally:
            await self.stop()

    async def cruise(self):
        """Плавний хід: кадр кожні 0,1 с з останніми X Y, поки їх оновлюють."""
        await self.connect()
        try:
            while time.time() - self.live[2] < 0.35:
                x, y, _ = self.live
                await self.c.write_gatt_char(WR, frame(2, 2, 0, [x, 0, y, 0]), response=False)
                await asyncio.sleep(0.1)
        finally:
            await self.stop()

    async def close(self):
        await self.stop()
        if self.c and self.c.is_connected:
            await self.c.disconnect()


async def main():
    bot = Bot()
    try:
        await bot.connect()
    except Exception as e:  # робот ще вимкнений: підключимося на першій команді
        print(f"NOT CONNECTED: {e}", flush=True)
    done = asyncio.Event()

    async def handle(r, w):
        line = (await r.readline()).decode().strip()
        t = time.time()
        try:
            if line == "ping":
                msg = "ok connected" if bot.c and bot.c.is_connected else "ok disconnected"
            elif line == "rx":
                now = time.time()
                msg = "ok " + " | ".join(f"{k}: {b.hex(' ')} ({now - t:.1f}s ago)" for k, (t, b) in sorted(bot.last.items()))
            elif line == "quit":
                async with bot.lock:
                    await bot.close()
                msg = "ok bye"
                done.set()
            elif line.startswith("live "):
                x, y = map(int, line.split()[1:])
                if not (0 <= x <= 255 and 0 <= y <= 255):
                    raise ValueError("live: X/Y 0..255")
                if t < bot.deaf:                   # щойно був stop: запізнілі live не мають рушити тіло знову
                    raise ValueError("stop")
                bot.live = (x, y, t)
                if not bot.lock.locked():
                    async def go():
                        async with bot.lock:
                            bot.job = asyncio.ensure_future(bot.cruise())
                            try:
                                await bot.job
                            except asyncio.CancelledError:
                                pass
                            except Exception as e:
                                print(f"live: {e}", flush=True)
                    bot.keep = asyncio.ensure_future(go())
                w.write(b"ok\n")
                await w.drain()
                w.close()
                return
            else:
                steps = parse(line.split())
                if line == "stop":
                    bot.deaf = t + 1
                if line == "stop" and bot.job and not bot.job.done():
                    bot.job.cancel()  # не чекати, доки доїде: run() у finally сам шле STOP
                async with bot.lock:
                    bot.job = asyncio.ensure_future(bot.run(steps))
                    try:
                        await bot.job
                        msg = f"ok {int((time.time() - t) * 1000)}"
                    except asyncio.CancelledError:
                        msg = f"ok обірвано на {int((time.time() - t) * 1000)}"
        except Exception as e:  # STOP уже пішов у run(); сюди падають помилки розбору і зв'язку
            msg = f"err {e}"
        print(f"{line} -> {msg}", flush=True)
        w.write((msg + "\n").encode())
        await w.drain()
        w.close()

    srv = await asyncio.start_server(handle, HOST, PORT)
    print(f"LISTEN {HOST}:{PORT}", flush=True)
    async with srv:
        await done.wait()


if __name__ == "__main__":
    asyncio.run(main())
