# ADR 0062: compressed swap in RAM, opt-in. `on` has tulsi.memory.zram turned on (the
# installer's Memory page, or one line) and gets a small swap file like the
# installer's "small" swap choice; `off` is the default, without it.
{ self }:
let
  machine =
    zram:
    { ... }:
    {
      imports = [ self.nixosModules.default ];
      tulsi.memory.zram.enable = zram;
      virtualisation.memorySize = 1024;
    };
in
{
  name = "zram";

  nodes = {
    on = machine true;
    off = machine false;
  };

  testScript = ''
    start_all()

    with subtest("zram swap is on, zstd, half the memory, before the disk swap"):
        on.wait_for_unit("multi-user.target")
        on.wait_until_succeeds("grep -q '^/dev/zram0 ' /proc/swaps")
        # Test VMs clear swapDevices, so the disk swap is turned on here, with the
        # priority NixOS gives one (none: the kernel's, below zero).
        on.succeed(
            "dd if=/dev/zero of=/var/swapfile bs=1M count=256 status=none",
            "chmod 600 /var/swapfile",
            "mkswap /var/swapfile",
            "swapon /var/swapfile",
        )
        algo = on.succeed("cat /sys/block/zram0/comp_algorithm")
        assert "[zstd]" in algo, algo
        disksize = int(on.succeed("cat /sys/block/zram0/disksize"))
        memtotal = int(on.succeed("awk '/^MemTotal:/ {print $2}' /proc/meminfo")) * 1024
        assert abs(disksize - memtotal // 2) < 16 * 2**20, (disksize, memtotal)
        prio = {
            line.split()[0]: int(line.split()[4])
            for line in on.succeed("tail -n +2 /proc/swaps").splitlines()
        }
        assert prio["/dev/zram0"] > prio["/var/swapfile"], prio

    with subtest("the kernel is tuned for zram, zswap off"):
        for key, value in {
            "vm.swappiness": "180",
            "vm.page-cluster": "0",
            "vm.watermark_boost_factor": "0",
            "vm.watermark_scale_factor": "125",
        }.items():
            got = on.succeed(f"sysctl -n {key}").strip()
            assert got == value, (key, got)
        on.succeed("grep -qw 'zswap.enabled=0' /proc/cmdline")
        on.succeed("grep -qx N /sys/module/zswap/parameters/enabled")

    with subtest("more than the free memory goes to zram, not the OOM killer"):
        # `tail -n 1` keeps a line in memory until its end; 800 MiB of zeros has none.
        def swapped_out():
            return int(on.succeed("awk '$1 == \"pswpout\" {print $2}' /proc/vmstat"))
        before = swapped_out()
        on.succeed("head -c 800M /dev/zero | tail -n 1 > /dev/null")
        assert swapped_out() > before, (before, swapped_out())
        # zram took it: its device saw the writes.
        writes = int(on.succeed("awk '{print $5}' /sys/block/zram0/stat"))
        assert writes > 0, writes
        on.fail("journalctl -k | grep -i 'out of memory'")

    with subtest("turned off: no zram swap, the kernel's own settings"):
        off.wait_for_unit("multi-user.target")
        off.fail("grep -q '^/dev/zram' /proc/swaps")
        off.fail("grep -qw 'zswap.enabled=0' /proc/cmdline")
        assert off.succeed("sysctl -n vm.swappiness").strip() == "60"
  '';
}
