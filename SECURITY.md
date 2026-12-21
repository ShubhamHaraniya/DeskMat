# Security

DeskMat runs programs on your PC when a paired phone asks for it, so pairing is the important boundary.

## What protects you
- **Only this PC by default.** The server listens on 127.0.0.1; the phone gets there through the USB cable. Wi-Fi is off until you switch it on.
- **Encrypted and pinned.** TLS everywhere. The phone accepts only the certificate whose fingerprint it saw while pairing.
- **Pairing** needs a 6-digit code that works once, for 2 minutes, with 5 tries. After that each phone has its own 256-bit token. The PC stores only its hash.
- **Unpairing** disconnects that phone at once. Unpairing on the phone tells the PC too (when connected), so its token stops working.
- **On the phone** the token is encrypted with a key in the Android Keystore. The editing PIN locks for a minute after 5 wrong tries, longer each time after that.
- **Approval for risky edits.** When a phone's edit adds or changes a button that can start programs, run scripts, type, shut down or open links
  with any protocol, the edit waits in the PC window until you allow it (Settings → *Ask before phones add programs or scripts*, on by default).
- **Permissions per phone** (Phones): *Press and edit*, *Press only*, *No programs or scripts* (refuses launches, scripts, typing, shortcuts,
  system actions and plugin actions) or *Look only*. Every press, and every refused one, is listed under History.
- **A time limit** stops any press after 120 seconds (Settings), and pressing it again or *Stop everything* stops it sooner, including programs a script started.
- **Wi-Fi discovery** (UDP 8767, only while Wi-Fi is allowed) answers only a phone that already knows the first half of this PC's certificate
  fingerprint, and the answer holds only the PC's addresses. Connecting still needs the full certificate and the phone's own token.
- **The PC window** answers only on 127.0.0.1 and only with a random key made at each start, so web sites you visit can't use it.
- **Plugin passwords** are encrypted with your Windows account (DPAPI). They are never sent to a phone or put in a backup.
- **Updates** must be signed with the publisher's Ed25519 key, and never go back to an older version. The check is off by default.
- **PC shortcuts** are registered with Windows. DeskMat does not read your typing, except while you record a macro in the PC window:
  the recorder listens only after you click Record, stops after 60 seconds at most, and keeps what it heard only in that button.
- **Android platform-tools** are downloaded only when you click the button, straight from Google (dl.google.com), into DeskMat's own folder.

## What to know
- **A paired phone can do what its buttons do.** With approvals switched off it can also add scripts without asking. Unpair a lost phone, and give
  phones other people use fewer rights. The phone's editing PIN stops curious hands; it is not a barrier against an attacker.
- **Home-screen widgets and the Quick Settings button** press a button without opening the app. Buttons that ask "Are you sure?" can't be chosen
  for them, and the Quick Settings button asks to unlock the phone first.
- **Plugins are programs** with the same rights as you. Read one before you switch it on.
- **Backups, templates and Stream Deck profiles from others** can contain scripts, shortcuts, typing and links. DeskMat lists them before restoring.
- **Other programs running under your Windows account** can read DeskMat's files, including its TLS key, and can ask Windows to decrypt the plugin
  passwords. DeskMat can't protect against those.
- **USB debugging** gives a trusted PC control over the phone. Trust only your own PC, and switch it off if you use only Wi-Fi.
- The setup program has no paid code-signing certificate, so Windows SmartScreen warns about an unknown publisher.

## Reporting a problem
Please report it privately through the repository's *Security → Report a vulnerability* page, not in a public issue.
