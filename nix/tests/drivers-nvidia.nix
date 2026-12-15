# ADR 0029 / Phase 11 Wave 11B: NVIDIA proprietary driver standardization on
# xstans built-in modesetting + nvidia-drm.modeset=1 + nvidia-drm.fbdev=1 +
# nvidia-gbm + GLVND (zero legacy Xorg nvidia_drv.so ABI coupling).
# The VM has no physical NVIDIA GPU, so we verify kernel modules, cmdline,
# GBM/GLVND/Vulkan userspace stack, xstans.conf modesetting wiring, and clean
# xstans startup on the VM's DRM/KMS device.
{ self }:
{
  name = "drivers-nvidia";

  # The node allows unfree software, as the Drivers app does.
  node.pkgsReadOnly = false;

  nodes.machine =
    { lib, ... }:
    {
      imports = [ self.nixosModules.default ];
      # Test VMs force the modesetting driver (mkVMOverride); preserve "nvidia"
      # so NixOS's hardware.nvidia stack builds kernel modules & nvidia-gbm.
      services.xserver.videoDrivers = lib.mkOverride 9 [ "nvidia" ];
      nixpkgs.config.allowUnfree = true;
      tulsi.display = {
        server = "xstans";
        xstans = {
          capMode = "enforce";
          compositorMode = "native";
        };
      };
      tulsi.drivers.app.enable = true;
      tulsi.drivers.nvidia = {
        enable = true;
        branch = "production";
        open = true;
      };
      tulsi.dwm.enable = true;
      ocimum.greeter.enable = true;
      virtualisation.memorySize = 1536;
    };

  testScript = ''
    import json

    machine.wait_for_unit("greetd.service", timeout=120)

    with subtest("NVIDIA open kernel modules are built for this kernel and legacy_470 is gated"):
        version = machine.succeed("modinfo -F version nvidia").strip()
        system = json.loads(machine.succeed("cat /etc/tulsi/drivers.json"))
        assert version == system["nvidia"]["production"]["version"], (version, system)
        assert "MIT" in machine.succeed("modinfo -F license nvidia"), "not the open modules"
        kernel = machine.succeed("uname -r").strip()
        assert kernel.startswith(system["kernel"].rsplit(".", 1)[0]), (kernel, system["kernel"])
        assert system["nvidia"]["legacy_470"]["available"] is False, system["nvidia"]["legacy_470"]
        assert "nvidia-gbm" in system["nvidia"]["legacy_470"]["reason"], system["nvidia"]["legacy_470"]

    with subtest("nvidia-drm KMS cmdline, nvidia-gbm, GLVND/Vulkan ICDs & session env are wired"):
        cmdline = machine.succeed("cat /proc/cmdline")
        assert "nvidia-drm.modeset=1" in cmdline, cmdline
        assert "nvidia-drm.fbdev=1" in cmdline, cmdline

        machine.succeed("test -e /run/opengl-driver/lib/gbm/nvidia-drm_gbm.so")
        machine.succeed("test -e /run/opengl-driver/lib/libGLX_nvidia.so.0")
        machine.succeed("ls /run/opengl-driver/share/vulkan/icd.d/*nvidia* >/dev/null")
        machine.succeed("ls /run/opengl-driver/share/glvnd/egl_vendor.d/*nvidia* >/dev/null")

        env_out = machine.succeed("sh -lc 'echo $GBM_BACKEND,$__GLX_VENDOR_LIBRARY_NAME'").strip()
        assert env_out == "nvidia-drm,nvidia", f"unexpected NVIDIA session env: {env_out!r}"

    with subtest("xstans starts cleanly via built-in modesetting without legacy nvidia_drv.so"):
        machine.wait_until_succeeds("pgrep -x xstans", timeout=120)
        pid = machine.succeed("pgrep -o -x xstans").strip()
        exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
        cmdline = machine.succeed(f"tr '\\0' ' ' < /proc/{pid}/cmdline").strip()
        assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
        assert "-compositor native" in cmdline, cmdline

        # Verify xstans.conf uses built-in modesetting + GlxVendorLibrary nvidia + AutoAddGPU
        conf_path = [tok for tok in cmdline.split() if tok.endswith("-xstans.conf")][0]
        conf_text = machine.succeed(f"cat {conf_path}")
        assert 'Driver "modesetting"' in conf_text, conf_text
        assert 'Option "GlxVendorLibrary" "nvidia"' in conf_text, conf_text
        assert 'Option "AutoAddGPU" "true"' in conf_text, conf_text
        assert 'Driver "nvidia"' not in conf_text, conf_text
        assert "nvidia_drv.so" not in conf_text, conf_text
  '';
}
