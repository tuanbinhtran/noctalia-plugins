# AirPlay Receiver

Receive iPhone and iPad screen mirroring from the Noctalia bar. UxPlay opens the mirrored video in a native Wayland window, separate from the panel.

## Requirements

- Noctalia 5.4+ in a Wayland session (including Niri).
- `uxplay` 1.73.7 or newer, `python3` 3.9 or newer, and `gst-inspect-1.0`.
- GStreamer with `waylandsink`, `h264parse`, and an H.264 decoder. Install the GStreamer libav plugin for software decoding and the AAC/ALAC decoders used by UxPlay. Hardware decoding also needs a compatible GStreamer element and GPU driver.
- Local network discovery. For UxPlay packages built against Avahi, Avahi must already be running. Builds with UxPlay’s internal mDNS do not need Avahi.

On **Fedora**, look for `uxplay`, `python3`, `gstreamer1`, `gstreamer1-plugins-bad-free`, and `gstreamer1-plugin-libav`. On **Arch**, use [`uxplay` from the AUR](https://aur.archlinux.org/packages/uxplay), `python`, `gstreamer`, `gst-plugins-bad`, and `gst-libav`. See the [UxPlay documentation](https://github.com/FDH2/UxPlay#running-uxplay) for other distributions and codec options. The plugin installs nothing and never changes firewall rules.

## Install and use

[Add this repo as a Noctalia plugin source](../README.md#install), then enable AirPlay Receiver:

```sh
noctalia msg plugins enable tuanbinhtran/airplay-receiver
```

Add **AirPlay Receiver** to your bar in Noctalia’s bar settings (`tuanbinhtran/airplay-receiver:bar` in TOML). Left-click to open the panel; right-click to start or stop the receiver. You can also open the panel without a bar widget:

```sh
noctalia msg panel-toggle tuanbinhtran/airplay-receiver:panel
```

Turn on the receiver. On your iPhone or iPad, open **Control Center → Screen Mirroring**, select your receiver, and enter the four-digit PIN shown in the Noctalia panel. **New PIN** restarts the receiver and disconnects any current stream. Stop the receiver when you’re done.

## Settings

Open the gear in the panel or the plugin settings in Noctalia. Changes to receiver options apply the next time you turn it off and back on.

| Setting | Default |
| --- | --- |
| Receiver name | System hostname (long hostnames are shortened to 50 UTF-8 bytes) |
| Require a pairing code | On |
| Password compatibility | Off; use a four-digit password instead of Apple PIN pairing |
| Maximum frame rate | 30 FPS; 60 FPS is also available |
| Requested resolution | 1920 × 1080; the sender may negotiate a different size |
| H.264 decoding | Auto; Hardware requires a detected decoder, Software forces libav |
| Audio | On |
| Low latency | Off; disabling timestamp synchronization can introduce audio/video drift |
| Automatic startup | Off; when enabled, starts on plugin load |

For keybinds, replace `toggle` below with `start`, `stop`, or `rotate` as needed:

```sh
noctalia msg plugin tuanbinhtran/airplay-receiver:service all toggle
```

## Notes

- Start both devices on the same trusted LAN with multicast discovery allowed. If the receiver is missing on iOS, check UDP 5353 (mDNS), client isolation, and whether the firewall allows UxPlay’s connections. UxPlay uses its default dynamic ports. No root access is required to run the plugin.
- This plugin owns its own UxPlay instance, does not read a standalone UxPlay configuration, and does not stop existing UxPlay processes. It uses the Noctalia user session’s Wayland environment, not a systemd unit.
- If the iPhone repeatedly asks for the PIN, enable **Password compatibility** in the receiver settings, turn the receiver off and back on, and enter the **AirPlay password** from the panel. This uses UxPlay’s legacy Digest authentication, which is weaker than Apple PIN pairing. Use it only on a trusted LAN.
- The pairing code lives in memory and is passed to UxPlay (`-pin` or `-pw`), so users who can inspect its process command line can see it. It is not saved in settings or sent to notification history.
- With PIN authentication on, starting the receiver or selecting **New PIN** gives it a fresh AirPlay identity. The receiver name stays the same, but the sending device must pair again instead of reusing a cached pairing.
- UxPlay has no stable event API. The plugin follows the mirroring session via UxPlay’s local output and shows a device name/model only when available. **Ready to mirror** means UxPlay registered the receiver, not that another device can reach it. Audio-only playback is not tracked; DRM-protected content may not mirror.
