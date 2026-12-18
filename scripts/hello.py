"""Перше знайомство: знайти Mibot, підключитися, послухати телеметрію. Без команд руху."""
import asyncio
import sys
import time

from bleak import BleakClient, BleakScanner

SVC = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WR = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
RD = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
SCAN_S = 90


def frame(b1, b2, b3=0, data=()):
    f = bytearray(20)
    f[0:4] = bytes([0x55, b1, b2, b3])
    f[4:4 + len(data)] = bytes(data)
    x = 0
    for v in f[:18]:
        x ^= v
    f[18], f[19] = x, 0xAA
    return bytes(f)


def is_robot(dev, adv):
    name = (adv.local_name or dev.name or "").lower()
    return "mibot" in name or SVC in [u.lower() for u in adv.service_uuids]


async def main():
    seen = {}

    def match(dev, adv):
        seen[dev.address] = (adv.local_name or dev.name, adv.rssi)
        return is_robot(dev, adv)

    print(f"scan up to {SCAN_S}s", flush=True)
    dev = await BleakScanner.find_device_by_filter(match, timeout=SCAN_S)
    if not dev:
        print("NOT FOUND; seen:")
        for a, (n, r) in sorted(seen.items(), key=lambda i: -i[1][1]):
            print(" ", r, n, a)
        sys.exit(1)
    print("FOUND", dev.name, dev.address, "rssi", seen[dev.address][1], flush=True)

    t0 = time.time()

    def rx(_, data):
        b = bytes(data)
        note = ""
        if b[:5] == bytes([0x55, 2, 6, 0, 0xC8]) and len(b) >= 10:
            note = f"  <- battery {int.from_bytes(b[8:10], 'big')} mV"
        elif b[:5] == bytes([0x55, 1, 5, 1, 6]):
            note = "  <- charger plugged in, motors locked"
        print(f"{time.time() - t0:5.1f} RX {b.hex(' ')}{note}", flush=True)

    async with BleakClient(dev, timeout=20) as c:
        print("CONNECTED", c.is_connected)
        for s in c.services:
            for ch in s.characteristics:
                print("  ", s.uuid, ch.uuid, ch.properties)
        await c.start_notify(RD, rx)
        await asyncio.sleep(2)
        for label, data in (("handshake", bytes([0x57, 1, 2, 0xAA])), ("connect", frame(1, 1))):
            print("TX", label, data.hex(" "), flush=True)
            await c.write_gatt_char(WR, data, response=True)
            await asyncio.sleep(2)
        await asyncio.sleep(8)
    print("DISCONNECTED cleanly")


asyncio.run(main())
