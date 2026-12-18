import asyncio
from bleak import BleakScanner
async def main():
    d = await BleakScanner.discover(timeout=12, return_adv=True)
    print("total", len(d))
    for dev, adv in d.values():
        n = adv.local_name or dev.name or ""
        nus = any(u.lower().startswith("6e400001") for u in adv.service_uuids)
        if nus or "mi" in n.lower():
            print(dev.address, repr(n), adv.rssi, adv.service_uuids)
asyncio.run(main())
