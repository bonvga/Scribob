import sounddevice as sd

print("Micros d'entrée disponibles :")
for idx, dev in enumerate(sd.query_devices()):
    if dev.get("max_input_channels", 0) > 0:
        print(f"{idx:3}  {dev['name']}")
