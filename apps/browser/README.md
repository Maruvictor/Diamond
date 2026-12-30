# Diamond Web

A one-page browser for the J36 Ultra, built on the WebKitGTK engine that the
Android runtime already includes. Pages run in WebKit's sandbox. The app runner
makes the runtime the real root for this app, because the sandbox cannot start in a chroot.

Move the pointer with the stick and click with A. X opens the address bar and
Y opens the menu. L1 and R1 scroll by a page. B goes back.

- Sign-ins stay in private storage. Clear them from the menu.
- Downloads, camera, microphone and location are off.
- Memory is limited. Turn JavaScript off in the menu if a page is too heavy.
