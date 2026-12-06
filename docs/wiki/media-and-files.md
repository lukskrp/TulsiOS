# Media and files

## What opens what

| | Ocimum Desktop | SonicDE | dwm |
| --- | --- | --- | --- |
| PDF | Xreader | Okular | zathura |
| Pictures | Xviewer | Gwenview | Xviewer |
| Camera RAW photos | Pix | Gwenview | Xviewer |
| Music | Celluloid | Elisa | mpv |
| Video | Celluloid | Celluloid | mpv |
| Archives (ZIP, 7z, RAR, tar) | Unfold | Ark | Xarchiver |

To open a kind of file with another app every time, right-click a file of that kind,
choose **Open With → Other Application**, pick the app and tick **Set as default**
(in Ecco on SonicDE: **Open With → Other…**, then **Remember application
association**).

Want a music library with albums, playlists and podcasts? Install **Rhythmbox** from
the Software Center (it is on the Featured page).

## Ocimum Desktop's apps

Ocimum Desktop comes with the apps Linux Mint 27 made to replace GNOME's:

- **Calendar** (Clockenstein): your calendars and events, on this computer, Google
  Calendar or a CalDAV server such as Nextcloud. The panel's clock shows the day's
  events from it, and it reminds you of them.
- **Terminal** (Velocitty), in the panel next to Files and the browser. Themes from
  the Themes app colour it too.
- **Archive Manager** (Unfold): opens and makes ZIP, 7z, RAR, tar and more. In Files,
  right-click an archive for **Extract Here** or **Extract To…**, or files for
  **Compress…**.
- **System Monitor** (Superlight): programs, memory, disks, temperatures and the
  battery's history.
- **Book Reader** (Xepub) for EPUB books.

GNOME Online Accounts stays: Files opens the online drives of the accounts added there
(OneDrive, and Google Drive where Google still allows it).

## VLC

If you ticked **VLC** on the installer's **Extra software** page, VLC plays all your
music and videos instead of the players above. VLC carries its own codecs, so it
plays MP3, H.264 and the other common formats even with "Patent-free formats only".
To add it later, with the same defaults, use `tulsi config`:

```nix
tulsi.defaultApps.vlc.enable = true;
```

`false` takes it away again and brings the usual players back. (VLC installed from
the Software Center is just an app: it shows in **Open With** but changes no
defaults.)

## Lunduke Video

**Lunduke Video** is a small player that needs little memory: GTK and mpv, no Qt. It
has playlists, drag and drop, and old-TV effects (CRT, black and white, VHS). Tick it
on the installer's **Extra software** page, and it plays all your music and videos
(VLC still does if you ticked both). If you chose **GTK only** with Ocimum Desktop
or dwm, ticking VLC gives you Lunduke Video instead, since VLC is made with Qt. To add
it later:

```nix
tulsi.defaultApps.lundukeVideo.enable = true;
```

## GTK only

Ocimum Desktop and dwm are made with GTK. Apps made with Qt bring its libraries along,
which takes disk space and memory. For a small computer, the installer's **Toolkit**
page has **GTK only (Ocimum Desktop and dwm)**: nothing made with Qt is installed,
about 870 MB less. VLC and Lutris are skipped on the Extra software page.

SonicDE uses both toolkits: it is made with Qt, and Qt and KDE themselves bring GTK
along, as do TulsiOS's own tools. So on SonicDE this choice changes nothing; pick
Ocimum Desktop or dwm for the smallest install.

Either way, the Software Center marks apps of the other family with a small **Qt**
(on SonicDE: **GTK**) beside the name; point at it to see why. The choice is one line
in `/etc/nixos/configuration.nix`, which `tulsi config` can change:

```nix
tulsi.toolkit.only = true;
```

## Paint

Every desktop comes with **Lunduke Paint** for drawing and touching up pictures:
layers, selections, adjustments and effects. Open a picture with it from
**Open With**. It saves its own OpenRaster (`.ora`) projects with all their layers,
and exports PNG, JPEG, BMP and GIF. To leave it out:

```nix
tulsi.defaultApps.paint.enable = false;
```

For bigger photo work, GIMP and Krita are on the Software Center's Featured page.
GIMP comes with Photoshop's layout and shortcuts already set up (move tool first,
Ctrl+J duplicates a layer); to add it during installation, tick it on the
installer's **Extra software** page.

## Handwritten notes

Tick **Xournal++** on the installer's **Extra software** page for handwritten
notes, sketches and PDF annotation with a pen or a finger: layers, shapes, LaTeX
and lined or squared paper. Or install it later from the Software Center; either
way it is an ordinary package you can remove again.

## Solitaire

TulsiOS offers one game: tick **Solitaire (AisleRiot)** on the installer's **Extra
software** page for over 80 patience card games, from Klondike and FreeCell to
Spider. It's in the menu under Games, on every desktop. More games are in the
Software Center.

## Codecs

During installation the **Media** page asks whether to play all common formats.
With the default, "Play all common media", every app plays MP3, AAC, H.264, H.265
and the other common formats, DVDs play, and RAR and 7z archives open.

If you picked "Patent-free formats only", the video player still plays most
videos, but other apps may not play MP3 or MP4 files. To turn the codecs on later,
open the **Welcome** window and its **Media** page, and click **Turn On Codecs**.
Or add this to your configuration with `tulsi config`:

```nix
tulsi.codecs.enable = true;
```

Turning them off again is the same line with `false`, or undo the change in the
Software Center's **History**.

## Microsoft fonts

Documents made on Windows often use Arial, Times New Roman or Verdana. Without
them, LibreOffice uses look-alike fonts, so pages can break differently. The
installer's **Extra software** page offers **Microsoft fonts**; later you can add
them with `tulsi config`:

```nix
tulsi.fonts.microsoft.enable = true;
nixpkgs.config.allowUnfree = true;
```

These fonts are not free software, so they need unfree software turned on (the
second line).

## Right-click actions

In the file manager (Nemo on Ocimum Desktop, Ecco on SonicDE), right-click files
for:

- **Explain with Assistant:** the Assistant reads a text file, PDF or document and
  explains it. It gets the file's text in its question, which you can see in the
  chat, not the file itself.
- **Send via LocalSend:** send the files to a phone or computer nearby.
- **Resize Images…**, **Convert to JPG**, **Convert to PNG**, **Combine into a
  PDF**: for pictures.
- **Convert to MP3:** for music and videos.
- **Convert to PDF:** for documents, when LibreOffice is installed.

Conversions always make a new file next to the original, such as
`photo (resized).jpg`; the original stays as it is. In a terminal (also on dwm):
`tulsi-file-tools resize --width 1024 --no-window photo.jpg`.

## Web apps

Websites can be apps in the menu, each in its own window with its own logins.
The Software Center's **Featured** page suggests some (Claude, ChatGPT, Gemini,
Proton Mail, YouTube Music, Google Docs): click **Add to Menu**. For any other
site, open **Web Apps** from the menu, or in a terminal:

```sh
tulsi-webapp add "My Bank" https://bank.example
tulsi-webapp list
tulsi-webapp remove "My Bank"
```

Removing a web app also removes its cookies and logins.
