# NoGGy's PPSSPP build

Builds PPSSPP v1.19.3 for the TrimUI Smart Pro. Needs docker with ARM64 emulation (qemu binfmt), and takes 20 minutes or more.

```
mkdir extra && cp ../../board/allwinner/a133/patches/ppsspp/0{03,04,05,06,07,08,09,10,11}-*.patch extra/
./build.sh -p extra -o out
```

`patches/base` holds the Batocera and Knulli patches the stock package has. The build first runs `bench/psp` (a small test program we wrote) to learn which code matters, then optimises for that.
Copy `out/PPSSPP` into the core folder for `noggy/update/make-package.sh`.
PPSSPP is licensed under the GPL, version 2 or later, and so are these patches.
