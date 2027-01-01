# Sounds for an Echo

The same twenty sounds as in
[frontend/sounds](../custom_components/marble_run/frontend/sounds), in the format that Amazon accepts. An Echo gets
them from here through jsDelivr, see [Amazon Echo](../README.md#amazon-echo). They are not part of the installation.

Who changes a sound makes this copy of it as well, from the folder of the repository:

```bash
ffmpeg -i custom_components/marble_run/frontend/sounds/bell.mp3 -map_metadata -1 -ac 2 \
  -c:a libmp3lame -b:a 48k -ar 24000 -write_xing 0 -id3v2_version 0 echo-sounds/bell.mp3
```

Commit it first. Then enter this commit as `SOUNDS_COMMIT` in
[echo.py](../custom_components/marble_run/echo.py), otherwise an Echo keeps playing the old one.

Where the sounds come from, and their licenses, is written next to the originals.
