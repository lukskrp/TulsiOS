# ADR 0058: Bring Your Things from Windows. A second disk holds a stand-in
# Windows (NTFS, with Windows\System32 and a user's folders and Edge bookmarks);
# tulsi-windows-import finds it, mounts it read-only through udisks, copies the
# user's folders without replacing anything, and writes their bookmarks.
{ self }:
{
  name = "windows-import";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      virtualisation.emptyDiskImages = [ 512 ];
      tulsi.welcome.enable = true;
      services.udisks2.enable = true;
      environment.systemPackages = [ pkgs.ntfs3g ];
      # `su` shells are not active local sessions: let alice mount, as she could at
      # the desktop (an internal disk asks for the administrator's password there).
      security.polkit.extraConfig = ''
        polkit.addRule(function(action, subject) {
          if (action.id.indexOf("org.freedesktop.udisks2.") == 0 && subject.user == "alice") {
            return polkit.Result.YES;
          }
        });
      '';
    };

  testScript = ''
    def alice(cmd):
        return f"su - alice -c '{cmd}'"

    machine.wait_for_unit("multi-user.target")

    with subtest("a stand-in Windows on the second disk"):
        users = "/mnt/Users/Alice"
        edge = f"{users}/AppData/Local/Microsoft/Edge/User Data/Default"
        machine.succeed(
            "mkntfs -Q -F -L Windows /dev/vdb",
            "mkdir -p /mnt && ntfs-3g /dev/vdb /mnt",
            "mkdir -p /mnt/Windows/System32 /mnt/Users/Public",
            f"mkdir -p {users}/Documents/Taxes {users}/Pictures '{edge}'",
            f"echo report > {users}/Documents/report.txt",
            f"echo pdf > {users}/Documents/Taxes/2025.pdf",
            f"echo windows > {users}/Documents/notes.txt",
            f"echo cat > {users}/Pictures/cat.jpg",
            "printf '%s' '{\"roots\":{\"bookmark_bar\":{\"name\":\"Favorites bar\",\"type\":\"folder\","
            "\"children\":[{\"type\":\"url\",\"name\":\"Bank\",\"url\":\"https://bank.example/\"}]}}}' "
            f"> '{edge}/Bookmarks'",
            "umount /mnt",
        )
        # alice already has notes of her own, which must stay.
        machine.succeed(alice("mkdir -p ~/Documents && echo mine > ~/Documents/notes.txt"))

    with subtest("it finds Windows and its users"):
        out = machine.succeed(alice("tulsi-windows-import --list"))
        print(out)
        assert "Windows on /dev/vdb" in out and "  Alice" in out, out
        assert "Public" not in out and "Wi-Fi passwords" in out, out
        # Mounted for alice, read-only.
        options = machine.succeed("findmnt -no OPTIONS -S /dev/vdb")
        assert "ro" in options.split(","), options

    with subtest("it copies the folders, replaces nothing, and saves the bookmarks"):
        out = machine.succeed(alice("tulsi-windows-import --copy Alice --bookmarks"))
        print(out)
        assert "Copied 3 files; 1 were already here" in out, out
        assert machine.succeed(alice("cat ~/Documents/Taxes/2025.pdf")).strip() == "pdf"
        assert machine.succeed(alice("cat ~/Pictures/cat.jpg")).strip() == "cat"
        assert machine.succeed(alice("cat ~/Documents/notes.txt")).strip() == "mine"
        page = machine.succeed(alice("cat ~/Documents/Bookmarks\\ from\\ Windows.html"))
        assert '<A HREF="https://bank.example/">Bank</A>' in page, page
        # Copying again finds everything already here.
        out = machine.succeed(alice("tulsi-windows-import --copy Alice"))
        assert "Copied 0 files; 4 were already here" in out, out
  '';
}
