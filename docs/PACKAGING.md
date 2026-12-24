# ClipCrop: packaged app

**Installer ban gaya (23 Dec 2026):** `ClipCrop.bat installer` -> `releases\ClipCrop_Setup_<version>.exe`. Banane wali files `installer\build.py` aur `installer\clipcrop.iss`, version number `clipcrop.iss` mein. Neeche ke 1 se 4 ho gaye; 5 (certificate) baaki. **Doosron ko dene se pehle** neeche ki "Poochna hai" wali cheezein dekho.

Jaanch: 2026-12-22. Ye maine licences padh kar likha hai, **kanooni salah nahi hai**. Paise lekar bechne se pehle "Poochna hai" wali cheezein un companies se poochni chahiye.

## Installer ko kya karna hai

1. Program ke folder mein `installed` naam ki khaali file rakhni hai. Tab ClipCrop settings, reels aur downloads `C:\Users\<naam>\ClipCrop` mein rakhta hai aur program ke folder mein kuch nahi likhta (`core/paths.py`, HOME). Bina is file ke sab pehle jaisa hai.
2. Python aur code (`.py`) saath mein rakhna hai. Ek akeli `.exe` (`ClipCrop.bat release`) mein AI se reel banana nahi chalega, kyunki AI `cli.py` ko Python se chalata hai.
3. `.clcp` par double click: `core/winopen.py` ka `register()` chalana hai, uninstall par `unregister()`.
4. Purane ClipCrop se aane par `data\`, `studio\`, `output\`, `config.yaml` wagairah naye folder mein copy hote hain: Settings → Folders → Bring in an older ClipCrop folder (`core/bring.py`).
5. "Unknown publisher" ki warning hatane ke liye code signing certificate kharidna padta hai.

## App ke andar jo jaata hai

| Cheez | Licence | Saath de sakte hain? |
|---|---|---|
| HyperFrames ka editor (`core/studio/editor`, humara badla hua) | Apache-2.0; andar mediabunny MPL-2.0 | Haan. `editor/LICENSE`, `editor/CREDITS.md` saath dena aur likhna ki humne badla hai |
| GSAP (`gsap.min.js`) | GSAP Standard "No Charge" (Webflow) | **Poochna hai.** Muft hai, lekin bina code ke animation banane wale tools mein mana hai agar wo Webflow ke animation builder se muqabla karein. ClipCrop ka editor is line ke paas hai |
| Python 3.14 | PSF | Haan, licence text saath hai |
| Inno Setup (sirf installer banata hai) | Apna licence, muft | Haan. Kamai karne wali app ke liye banane wale licence kharidne ki guzarish karte hain |
| Python packages | Zyadatar MIT / BSD / Apache. edge-tts LGPL-3.0, pyttsx3 aur certifi MPL-2.0 | Haan, sabke licence text saath mein |

## Jo user ke PC par download hota hai

| Cheez | Licence | Dhyan |
|---|---|---|
| FFmpeg | GPL (gyan.dev build) | Download karwana theek. Installer ke andar daalein to GPL ki shartein lagti hain (licence + source ka link) |
| HyperFrames, puppeteer, sharp | Apache-2.0 | Theek |
| Remotion | Apna licence: akele aur 3 logon tak ki team ko muft | Badi company ko kharidna hoga |
| ghost-editor ka music aur sounds (Mixkit) | Mixkit Free | Reels mein theek (kamaai wali bhi). App, tool ya template ke andar baantna mana hai |
| Lemo-Opuscar (99 styles) | Guides CC BY-NC 4.0, code MIT | Reels banana, kamaai wali bhi, theek. **Guides ko paid ya kamaai wali app ka hissa banane ke liye unse commercial licence chahiye** |
| cinetic, motion-skills, pixelfx, threejs-skills, ghost-editor (code) | MIT | Theek |
| shotcraft, motionmaxxing | Apache-2.0 | Theek |
| Pexels clips | Pexels licence, API ke niyam | Har user apni key daale. API ke niyam Pexels ka link dikhane ko kehte hain, app mein abhi nahi hai |

## Awaazein

- **Edge voice (online):** Microsoft ne kahin saaf nahi likha ki doosri app ise kamaai ke liye use kar sakti hai. Ye kabhi bhi band ho sakti hai. Bechne wali app ke liye saaf raasta Azure AI Speech (paid) hai. **Poochna hai.**
- **Piper ki awaazein** (unke MODEL_CARD se):

| Awaaz | Licence |
|---|---|
| Kristin, John, Norman, Bryce, Cori | Public domain |
| Joe, Reza | CC0 |
| Sam | Apache-2.0 |
| Alba | CC BY 4.0 (naam dena hoga) |
| Northern | CC BY-SA 4.0 |
| **Ryan (default)**, HFC Male, HFC Female, **Pratham, Priyamvada (Hindi)** | **CC BY-NC-SA 4.0: kamaai ke liye nahi** |
| Lessac, Rohan (Hindi), Amy, Alan, Kusal, Jenny | Apna alag licence, padhna baaki hai |

Kamaai wali reels mein offline awaaz chahiye to public domain ya CC0 wali chuno.

## `.clcp` files

File ke andar reel ka music, clips, font aur (Raw footage mein) poori recording jaati hai. Jaan-pehchaan mein edit ke liye bhejna ek baat hai. Internet par sabke liye daalne se pehle music aur font ka licence dekhna.
