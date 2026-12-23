# Ghar par: ClipCrop chalana, video/audio test, security review

Likha: 2026-12-22. Agar yehi laptop ghar ja raha hai to hissa 1 aur 2 chhod do, seedha 3 se shuru karo.

## 1. Folder le jaana

1. ClipCrop band karo.
2. Poora folder **copy** karo (cut nahi). Bahut saari chhoti files hain, isliye pehle zip bana lo to jaldi hoga.
3. `.venv` folder (417 MB) chhod sakte ho: doosre PC par wo naya banta hai.
4. `secrets.yaml` mein API keys hain. Folder kisi aur ko dena ho to pehle ise hata do.

## 2. Naye PC par pehli baar (internet chahiye)

1. **Node.js** install karo (nodejs.org). Studio isi se chalta hai.
2. `ClipCrop.bat` par double click: Python, FFmpeg aur baaki packages khud install hote hain.
3. ClipCrop → **Downloads** → **Raw footage (speech engine + model)**, lagbhag 1.7 GB. Iske bina "My face and voice" nahi chalega.
4. ClipCrop ke folder mein terminal khol kar Studio ka browser aur test ke packages lo:
   ```
   tools\hyperframes\node_modules\.bin\hyperframes.cmd browser ensure
   .venv\Scripts\python -m pip install -r requirements-mcp.txt pytest
   ```
5. Claude Code (ya Antigravity) install karke login karo.
6. ClipCrop → **Settings → Setup check**: jo laal ho wo baaki hai.

## 3. Video aur audio ka test

Phone seedha pakad kar 20 se 35 second ki video banao. Usmein jaan-boojh kar **ek line do baar** bolo, **ek "umm"** aur **ek lambi chup** rakho.

| # | Kya karna hai | Kya dekhna hai |
|---|---|---|
| 1 | Write scripts → **My face and voice** → Choose your video → Make with AI | Awaaz aur honth saath hain? Dohraayi line ek hi baar hai? "Umm" aur chup kat gayi, koi shabd to nahi kata? Chehra har scene mein jagah badalta hai? Captions sahi hain? |
| 2 | Wahi, par sirf audio (phone ka voice memo) | Awaaz saaf hai, scenes shabdon ke saath badalte hain |
| 3 | New reel → **Raw footage** → My voice, phir Me | Har frame par "take found" likha hai, reel theek banti hai |
| 4 | Write scripts → **AI voice** + Studio reel | Reel banti hai, neeche ki patti chalti hai |
| 5 | Studio → reel kholo, kuch badlo, **Finish** | Nayi video banti hai, gallery ka cover bhi badalta hai |

Kuch galat ho to reel ka naam aur kaunsa second, ye likh lena.

Automatic tests: `.venv\Scripts\python -m pytest -q`. Button, `node.bat`, MCP, UI aur "folder badalne par video dhoondhna" ke baad ye **abhi tak nahi chale hain**.

## 4. Security review: kahan tak hua

`/security-review` command yahan nahi chalti: use `origin/HEAD` chahiye aur wo commit kiya hua kaam hi dekhti hai. Review haath se karna hai, `git diff` aur nayi files (`git status`) par.

**Ho gaya**
- `node.bat` / `node.exe` reel ke folder mein ho to chal jaati thi. Fix: `core/studio/project.py` `hf_env()` (`NoDefaultCurrentDirectoryInExePath`). Is variable ke saath rakhi hui file nahi chali thi; app ke andar fix ke baad dobara nahi dekha.
- Reel ka apna code (Studio ke page aur capture dono mein) kuch nahi kar paaya: parent page, key, cookie, `PUT node.bat`, doosre ports, `file://` sab block. Koi file nahi bani.
- Preview par key ke bina doosre Host se maanga to 401 aaya, jawab mein key nahi thi.
- Padha, dikkat nahi mili: `page.html`, FFmpeg filters, awaaz ka code, `.clcp` ki jaanch, undo zip, `winopen.py`.

**23 Dec 2026: baaki chaaron dekhe, 6 kamiyan theek** (har ek ka test hai, pehle fail dekha)
1. **Sabse badi:** `.clcp` par double click se ClipCrop us file ke folder mein shuru hota tha, aur wahan padi nakli `agy.cmd` / `taskkill.exe` chal jaati thi. Fix: `winopen.leave_folder()`, `app.py` mein khulte hi.
2. Anjaan reel ka `LOOK.md` AI padh leta tha (STYLES.md `studio\*\LOOK.md` padhne ko kehti hai), chahe "trust" na kiya ho. Fix: trust karne tak naam `LOOK.md.untrusted`. Aur `studio-prepare` ab AI ko band reel ka folder nahi deta.
3. `.clcp` ke andar playlist `.txt`, `.json`, `.svg` naam se (ya BOM ke saath) ghus jaati thi, aur FFmpeg us se PC ki doosri video khol leta. Fix: `clcp._is_playlist`, aur clip sirf photo / video / audio ho sakti hai.
4. Facebook token web address mein tha, internet error mein screen par dikhta. Fix: ab header mein. Asli token se "Test" nahi dabaya.
5. Styles ki zip `..` se bahar likh sakti thi. Fix: `zf.extract`.
6. Studio ka server doosre Host ko bhi jawab deta tha (sirf reel ka naam aur folder dikhta, reel nahi). Fix: sirf `127.0.0.1:<port>`.

`mcp_server.py`: padha, `_studio()` sirf jaane hue folder leta hai aur band reel rokta hai. Kami nahi mili.

**Abhi bhi dhyan rakhna**
- "Do you trust the person who sent it?" par Yes ka matlab AI us reel ko padhega aur PC par command chala sakta hai. Anjaan ko hamesha No.
- Claude ko `secrets.yaml` padhne se roka hua hai; Antigravity ko sirf AGENTS.md mein likh kar mana hai, pakki rok nahi.
- `editor\` (HyperFrames ka editor) ka code review nahi hua.

## 5. Ghar par Claude ko ye likhna

ClipCrop ke folder mein Claude Code kholo aur likho:

> docs/GHAR_PAR.md aur progress.md padho. Security review hissa 4 se aage badhao, jo sabit ho use theek karo.

**Claude ke liye niyam** (Rohan ke, purani chat se): jawab Hinglish mein, chhote aur seedhe. App ka text English mein. Git commit, push ya GitHub nahi, jab tak Rohan na kahe; hisaab `progress.md` mein. Koi window, reel ya folder apne aap screen par mat kholo. Studio ke editor (`editor\`, `core\studio\editor\`) ko mat chhedo. HyperFrames 0.10.59 par hi rahe, uska Share button kabhi nahi. Facebook par kuch post nahi.
