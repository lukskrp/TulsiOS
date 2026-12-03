# Memory and swap

TulsiOS can keep part of your memory compressed, so you can run more at once before
anything has to close. It's off unless you turn it on.

## What it does

When memory gets full, Linux moves pages that haven't been used for a while out
of the way ("swap"). On TulsiOS they go to **zram**: a compressed area in the
memory itself, usually about a third of their size. It's much faster than swapping
to a disk, and it needs no swap partition.

zram can hold up to half your memory's worth of pages. It takes no room until
something is put there. It helps most with 8 GB of memory or less, virtual machines
(Windows Box) and local AI models; it costs a little processor time.

## Turning it on

- **When installing:** on the **Memory** page, choose **Compressed memory (zram)**.
- **Later:** add this line to your configuration (Nix Editor, or `tulsi config` in a
  terminal), then restart:

  ```
  tulsi.memory.zram.enable = true;
  ```

## Checking it

```
swapon --show
zramctl
```

If it's on, `/dev/zram0` is the compressed swap. If you chose a swap partition when installing,
it's listed too, with a lower priority: it's used only when zram is full, and for
hibernation.

## Turning it off

Remove the line (or change `true` to `false`), then restart. `tulsi undo` also
takes the change back.

## Advanced

The size, compression and kernel settings are ordinary NixOS options
(`zramSwap.memoryPercent`, `zramSwap.algorithm`, `boot.kernel.sysctl."vm.swappiness"`).
Your own value replaces TulsiOS's. See ADR 0062 for why each one was chosen.
