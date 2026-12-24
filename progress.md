# ClipCrop Studio: progress

Branch: `studio` · Plan: [docs/plans/2026-12-22-studio.md](docs/plans/2026-12-22-studio.md) · Design: [docs/specs/2026-12-22-studio-design.md](docs/specs/2026-12-22-studio-design.md)

Har task ke baad ye file update hoti hai. **Ghar ya doosre PC par: [docs/GHAR_PAR.md](docs/GHAR_PAR.md)** (setup, video/audio test, security review kahan tak hua).

## Kya kahan hai (23 Dec 2026, shaam)

| Kya | Kahan |
|---|---|
| Asli folder, office PC: code, reels, settings | `C:\Users\orcas\Downloads\ClipCrop-studio\ClipCrop-studio` |
| **Packaged app** (setup file, 27 MB) | asli folder ke andar `releases\ClipCrop_Setup_1.0.0.exe`. Sirf program hai, reels nahi. Is PC par abhi install nahi |
| Install hone ke baad app | `C:\Users\<naam>\AppData\Local\Programs\ClipCrop` |
| Install hone ke baad reels aur settings | `C:\Users\<naam>\ClipCrop` |
| Bani videos, reels ke editable folder, scripts | asli folder ke andar `output\`, `studio\`, `inbox\` |
| Temporary files | `C:\Users\<naam>\AppData\Local\ClipCrop`. "Edit footage" ke: `data\footage` (sirf aakhri video ke shots, 1 GB tak) |
| "Edit footage" ke kaam, seekhe hue templates | `data\edits`, `data\templates` |
| Git backup | `D:\ClipCrop-backup.git`: sirf code, 22 Dec 13:18 tak |
| Purani copies | `Downloads\ClipCrop-main` (GitHub wali, reels nahi), `Downloads\ClipCrop-studio\ClipCrop-studio.zip` (22 Dec raat) |

**23-25 Dec ka kaam** 25 Dec 2026 ko local commit ho gaya; D: backup aur GitHub par nahi hai.

## Ho gaya

| # | Kaam | Commit | Kaise check kiya |
|---|------|--------|------------------|
| 0 | Purana kaam commit: Downloads (Manim, HyperFrames, Remotion, styles), `cli.py timings`, Make with AI card | 4093e9b | 24 tests pass |
| 1 | `line_timings` voice bhi rakh sakta hai; `studio\` folder (gitignored) | 4093e9b | test pass |
| 2 | `cli.py studio-prepare inbox\file.json`: script → voice → timings → HyperFrames project (har part ka ek scene) | 4ba49fa | 5 tests; asli project bana (2 scenes, 4.6 s voice, status `studio`) |
| 3 | `cli.py studio-render <folder>`: HyperFrames render → `output\` mein MP4 + .txt + .srt, status `made` | 710218d | 3 tests; asli render 1080x1920, awaaz ke saath |
| 4 | Agent runner: Studio prompt, har event aage bhejna, `--continue` / `-c` se resume | c8b97e9 | 11 tests pass |
| 5 | Session: AI chalao, phir har project render; ek fail ho to baaki chalte rahein | 63e1ac8 | 6 tests pass |
| 6 | Studio window: local server (sirf 127.0.0.1, key ke saath), page (tabs, scene strip, arrows, agents, log, Finish), HyperFrames Studio iframe mein (proxy se) | aea2f76 | 7 tests; Browser pane mein page aur HyperFrames Studio khule |
| 7 | "Make reels with AI" card, AGENTS.md, Help; preview mein voice ka bug fix; app band = previews band | — | Asli Claude run: 16.6 s reel, MP4 + .txt + .srt, `made`; Edge mein voice load hoti hai; Live off + button asli app mein |
| 8 | Asli arrows (`.activity.jsonl` + AI ke writes) | — | tests; Antigravity asli check: helper chalta hai par stream mein uske writes nahi dikhte, isliye ek hi agent; asli Claude run mein motion aur review ke arrows |
| 9 | Pause / Resume; haath ka edit AI ko rokta hai; resume hamesha usi chat ka | — | tests; asli Claude run: Pause → haath ka edit → Resume, edit bacha raha |
| 10 | Scene +0.5 / −0.5 s, voice aur music ke saath | — | tests; asli voice ke saath |
| 11 | Library panel (photos, music, `sounds\`) | — | tests; Edge mein dikha |
| 12 | "AI se bolo", queue, music beats | — | tests; asli beats aur render; asli run: "scene 2 ka text bada karo" → scene 2 badla, reel dobara bani |
| + | Studio ab ClipCrop ke andar ek page hai (saari Studio reels ki list + editor usi window mein) | — | asli app window mein |
| + | HyperFrames editor ki apni copy: `editor\` (source) → `core\studio\editor\` (build); popup, Share, Export, logo, telemetry hataye, dark theme | — | asli Edge mein edit, save, undo, selection |
| + | Animation libraries (8) + `docs\studio\STYLES.md` guide: AI look aur techniques khud chunta hai | — | asli Antigravity run: `studio\2026-12-22-5ab7c6719b\`, 7.9 s reel |
| + | Look gallery (99), music + sound effects (`cli.py sounds`), theme yaad rehti hai, GSAP local | 3ce448c | asli Claude run: `studio\2026-12-22-cd98a46ef5\` (comic look, music, 6 sounds) |
| + | **Best / Fast** option; `cli.py studio-look` (poori reel ki check + photos 9-14 s mein); guide mein "jo hilta nahi wo image file" aur sahi safe area (x 120-888, y 288-1248) | commit nahi (Rohan ne mana kiya) | asli Claude Fast run: 8 s reel 4 min 5 s mein (pehle Best: 22 min), `studio\2026-12-22-8486c07919\` |
| + | **Captions**: Studio ke andar alag layer, on/off button, Settings ka font aur rang, Hindi bhi; scene lamba karo to saath khisakte hain | commit nahi | tests; asli Claude reel `studio\2026-12-22-8cce3e4c37\` |
| + | **Haath ke edit par AI ka khud rukna** asli run mein: 2.3 s mein ruka, Resume ke baad edit bacha | commit nahi | asli Antigravity run |
| + | Best ka naya time: 8 s reel 6 min 35 s (pehle 22 min). Fast: Claude 4 min 5 s, Antigravity 3 min 5 s | — | asli runs |
| + | Bina internet: Studio, preview, voice, captions chalte hain (bahar kuch nahi maangte) | — | Edge mein bahar ka internet band karke; render ka test nahi hua |
| + | "Ring": seedha `<svg>` haath se nahi hil sakta (HyperFrames ka server sirf HTML badalta hai). Editor ab sahi baat batata hai, aur AI nayi reels mein svg ko div mein rakhta hai | commit nahi | asli Edge mein |
| + | Review mein mili 4 kamiyan theek: adhoori reel "Done" dikhna, Stop ke baad purani baatein jaana, captions button se AI rukna, band page ki memory | commit nahi | tests |
| + | Downloads: ghost-editor ke saath music aur sounds bhi aate hain; 2 purane test errors theek | commit nahi | tests |
| + | "Watch live" ab pehle se off: reel peeche banti hai, Studio apne aap nahi khulta | commit nahi | chhupi window mein check |
| + | Stop ab render ko bhi rokta hai; Finish render ke dauraan band rehta hai aur percent dikhata hai; render fail ho to wajah page par; purani video nayi poori banne tak rehti hai | commit nahi | tests; asli render: Stop par saare process band |
| + | **Undo AI change** button: har "Tell the AI" se pehle reel ki copy (`.before-ai.zip`), dobara dabane par AI ka badlav wapas. Sirf ek step | commit nahi | tests; chhupe Edge mein asli page |
| + | **Boli hui line badalna**: scene ki line par click → nayi voice, timing, captions; design wahi. Apni recording wali reel mein nahi | commit nahi | tests; asli voice ke saath 6 s |
| + | AI ki badi check photos reel banne par hat jaati hain (`studio\` 315 MB → 96 MB) | commit nahi | tests; hatne ke baad `studio-look` chala |
| + | Awaaz banne mein fail hui reel dobara prepare hoti hai (pehle "Already prepared" bolkar toota folder deta tha) | commit nahi | tests |
| + | Apni audio (`mode: raw`) se Studio reel: jaanch ki, chalti hai (word times haath se diye, speech model download nahi hai) | — | asli render, 9.8 s |
| + | **My face and voice** (alag mode, "Make reels with AI" ke upar ka switch): apni phone video (ya sirf audio) do, baaki AI karta hai → aapki awaaz, aapke shabd, aur chehra (pehle/aakhri scene mein bada, beech mein card). Editor nahi badla. [Design](docs/specs/2026-12-22-my-recording-design.md) | commit nahi | tests; nakli chehre se asli Claude Fast run: 9.4 s reel 3 min 44 s mein (asli insaan ke video se test baaki) |
| + | **Tutorial**: left menu mein "Tutorial", 11 step, asli pages par. Pehli baar app khulne par khud chalta hai (`tutorial_seen` config mein) | commit nahi | tests; har step ki photo |
| + | **Settings ki jaanch**: har setting badal kar dekhi (save + asar). Theek kiya: Piper na ho to Edge se reel banti hai aur app bataati hai; galat size/rang/time save nahi hote; band karte waqt badlav nahi khota; gayab folder par na app atakti hai na reel; chuna hua Fonts folder restart ke baad bhi chalta hai; Clear temporary files reel bante waqt kuch nahi mitata; Setup check mein Studio, My face and voice, AI agent, Folders | commit nahi | tests; asli chhote render (60 fps/CPU, 30 fps/GPU) |
| + | **Upload or schedule** ab "Are you sure?" poochta hai: reels ke naam dikhata hai, Enter = No (sirf Publish now / Schedule mein; `cli.py upload` nahi poochta) | commit nahi | tests; kuch post nahi kiya |
| + | **`.clcp` file**: har Studio video ke saath banti hai (`core/studio/clcp.py`). Poori reel ek band (encrypted) file mein; Studio page → **Open a file** se doosre PC par bhi edit. Doosre ki file par pehle poochta hai "trust the sender?"; No = AI aur Library band. Naya package: `cryptography`. Chaabi code ke andar hai, isliye ye raaz rakhne ke liye nahi | commit nahi | tests; asli reel file se kholi: 19/19 files same, render bhi same; kharab reel (nakli) bahar ki file nahi padh paayi |
| + | **AI, model aur effort chunna**: Studio mein "Tell the AI" ke paas aur Write scripts page par. Yaad rehta hai (`config.yaml` ka `ai`). Antigravity ke models `agy models` se aate hain, Claude ke naam opus/sonnet/haiku/fable | commit nahi | tests; asli Claude (Haiku, Sonnet) aur Antigravity (Gemini Helium) se, chhupe browser mein |
| + | `.clcp` ab **New reel aur Batch** ki reels ki bhi: script, look, clips, music, font, recording. New reel page par khulti hai | commit nahi | tests; asli New reel aur Raw footage reel file se kholkar dobara banayi: video bilkul same (SSIM 1.0) |
| + | `.clcp` par **password** (Settings → Reel files, khaali = bina password) aur **double click se khulna** (sirf is user ke liye registry mein; khule hue ClipCrop mein hi khulti hai). Rohan ke PC par chalu kar diya | commit nahi | tests; alag chhupe ClipCrop se |
| + | **Installer ki taiyaari**: program ke paas `installed` file ho to user ki files `C:\Users\<naam>\ClipCrop` mein (`paths.HOME`). Abhi kuch nahi badla. Licences aur installer ki list: [PACKAGING](docs/PACKAGING.md) | commit nahi | tests; aise folder se chalaya jahan likhna mana hai |
| + | Downloads se Piper galat folder mein khulta tha (`piper\`, chahiye `tools\piper\`), isliye install hokar bhi "not installed" rehta | commit nahi | test |
| + | **"Umm" aur lambi chup apne aap katna** apni recording se (`core/raw/tidy.py`): My face and voice, aur New reel → Raw footage ke My voice / Me. Checkbox "Cut umms and long pauses" se band. Agle shabd se chipka "umm" nahi katta. Recording ek baar dobara suni jaati hai (Whisper ko ab umm likhne ko kaha jaata hai) | commit nahi | tests; 2 nakli awaaz (Hindi, English), kata hua audio Whisper ko dobara sunaya: saare shabd maujood |
| + | **Chehre ki jagah har scene mein alag**: poori screen, neeche ki aadhi, ya kona (`style.face`). AI chunta hai | commit nahi | tests; banaya hua chehra, asli render |
| + | Har kat par video ka ek frame kho sakta tha (honth awaaz se peeche); ab awaaz aur video barabar | commit nahi | test: 12 kat |
| + | Folder kahin aur le jaane par bani hui videos mil jaati hain (`library.load_state` naam se `output\` mein dhoondhta hai) | commit nahi | 8 asli reels par dekha: 8 mili; test pass (23 Dec, `tests/test_home.py`) |
| + | **UI safai** (`docs/specs/2026-12-22-ui-cleanup-design.md`): Write scripts mein do tab ("Copy prompt" button pehle kabhi dikhta hi nahi tha), Studio mein covers ki gallery, Recent se Studio reel seedha Studio mein, neeche ki patti kaam na ho to patli, Settings mein awaazon ke naam | commit nahi | har page ki photo dekhi (1180 se 1900 width). test pass (23 Dec, `tests/test_gui_layout.py`) |
| + | New reel: lamba title ab "Faceless / Raw footage" switch ko nahi dabata | commit nahi | test: 1360 aur 1180 width |
| + | Security: reel ke folder mein padi `node.bat` / `node.exe` ab nahi chalti (`project.hf_env`) | commit nahi | test pass (23 Dec). Review ka baaki hissa ghar par hua, neeche "Security review" |
| + | **MCP server** (`mcp_server.py`) dobara likha: pehle chalta hi nahi tha (`mcp` library install nahi thi, ab hai). Naye: Studio reel (sounds, prepare, look, render), apni recording sunna, chuni hui reel banana, Stop. Upload ka tool jaan-boojh kar nahi. ClipCrop ke andar wala Claude ise nahi chalata | commit nahi | test pass (23 Dec, `tests/test_mcp_server.py`) |
| + | Theme khulte hi app ke rang mita deta tha (saare pages) | commit nahi | test; 8 page + 3 pop-up jaanche |
| + | Speech model (large-v3-turbo) download ho gaya; 14 s ki recording sunne mein ~30 s | — | asli |
| + | Draft render nahi banaya: naapa, normal 21 s aur draft 23 s, koi fayda nahi | — | asli renders |

### Ghar ke PC par set up (22 Dec 2026, raat)

- Asli folder ab `C:\Users\Asus\Documents\ClipCrop-Studio` hai (office wali copy se bana). Desktop ka ClipCrop shortcut bhi yahi kholta hai. Purana `Documents\ReelMaker\ReelMaker` aur Downloads ki copies waise hi hain.
- Ghar ki 3 scripts, videos aur `inbox\` files jodi: ab 11 scripts, sabki video mil rahi hai. Jodne se pehle ki list: `data\library.json.before-merge`, `data\state.json.before-merge`. Dono jagah alag wali file `inbox\2026-12-22-what-is-api-ghar.json` naam se rakhi.
- `.venv` yahan ke Python 3.14 se bana; packages office wali `.venv` se copy kiye, kyunki download bahut dheere tha. Piper ki awaazein purane folder se aayin.
- Check: `ClipCrop.bat debug` se app khula; FFmpeg aur Piper taiyaar; office ke code par is PC mein 415 tests pass, 1 fail.
- Wo 1 fail (`test_it_leaves_his_page_mode_and_request_as_they_were`) app ka bug nahi: pehli baar wala Tutorial 1.2 s baad test ke beech khud khul jaata hai. Test theek karna baaki.
- Is PC par abhi asli render nahi kiya.

### Studio mein sab kuch drag ho, aur log terminal jaisa (22 Dec 2026, raat)

- **Drag:** AI ki likhi animation editor padh nahi paata tha, isliye "This animation is computed at runtime" aata tha. Ab reel khulte ya render hote waqt `core/studio/editable.py` scenes ko padhne layak banata hai (poora selector, aur hilane wali class pehle). Animation same rehti hai: 50 files, 4,467 gsap calls mein 0 fark (class ka kram badalne se pehle naapa). Kram par nirbhar CSS ya code: 0 jagah.
- Loop se hilne wali cheez khud drag nahi hoti. Lal diamond (auto keyframe) ab shuru mein band rehta hai, taaki drag poori animation ko hilaye.
- **Log:** hara terminal. `OK` aur `FAILED` AI ke asli result se aate hain (`ai_agent.steps`).
- Tests: Studio aur AI 238 pass. `test_gui_settings.py` ke 3 test yahan fail hote hain, kyunki wo maante hain ki Piper install nahi hai aur ghar par wo install hai.

### Pehli asli "My face and voice" reel (22 Dec 2026, raat)

- Rohan ki 30 s ki phone video se MCP reel, Antigravity se, app ke apne raaste se: `output\20261222_1713c4997b.mp4` (27 s). Honth aur awaaz mein 0 frame ka fark; saare shabd sunte hain.
- Is test se 3 galtiyan mili aur theek hui:
  1. Aadhi screen aur chhote card mein munh kat raha tha. Ab Windows ka face finder (`core/studio/faces.ps1`, offline) chehra dhoondta hai aur use beech mein rakhta hai.
  2. Poori screen wale chehre par caption munh ke upar tha. Ab ek line mein, y 1420-1530 par.
  3. Line ka aakhri shabd kat raha tha ("2024" ka "four"). Ab `core/raw/tidy.py` awaaz khatam hone tak rukta hai. Bahut shor wale kamre mein ye kaam nahi karta.
- Tests: recording 80, face aur captions 28 pass. Purani face reels apne aap nahi badlengi.

- Doosri face reel, sirf Antigravity se, bina kisi haath ke badlav ke (23 Dec 2026): `output\20261223_947c495194.mp4` (27 s, 11 minute mein bani). Upar ki teeno galtiyan is baar nahi aayi: chehra poora, caption munh se neeche, "2024" poora.

### Security review (23 Dec 2026)

- 6 kamiyan mili, sab theek, har ek ka test: [GHAR_PAR](docs/GHAR_PAR.md) hissa 4. Sabse badi: `.clcp` par double click karne se uske bagal mein rakha nakli program chal sakta tha.
- Isse pehle ka saara kaam commit hai (`463597c`). Review ke fixes agle commit mein. Office wale 4 commits se Claude ka naam hataya (23 Dec), isliye unke number badal gaye; D: wale backup mein purane hi hain.
- Tests: 449 pass, 4 fail, chaaron fixes se pehle bhi the. 3 Settings wale maante hain ki Piper installed nahi hai. 1 Tutorial wala tab fail hota hai jab PC busy ho: Tutorial 1.2 second baad khud khul kar test ke beech aa jaata hai.

### Baat-cheet wali reels: mili dikkatein (23 Dec 2026)

UPI, Courier OTP aur WhatsApp blue tick: ek reel mein 2-3 log. **Ek ek karke banani hain, ek saath nahi (Rohan ne kaha).**

| Dikkat | Ab |
|---|---|
| Poori reel mein ek hi awaaz thi | Har part ki apni: `voices`, `pitches` (style mein) |
| Roman Hinglish galat boli jaati hai ("kat gaye" -> "katals gaye") | `say`: wahi line Hindi spelling mein, utne hi shabd. Screen par Hinglish rehti hai |
| Awaaz service har line ke baad 0.8-1.6 s khamoshi chhodti hai | Jis reel mein `voices` hai usme kat jaati hai. Purani reels waisi hi |
| Lambi reel mein service beech mein connection tod deti hai | 2 baar ruk kar dobara maangta hai |
| Hindi ki sirf 2 awaazein hain (Madhur, Swara) | Pitch se alag kirdaar. **Kaan se sunna Rohan ko hai**, Claude sirf shabd jaanch sakta hai |
| Phone number "1930" ek number ki tarah bola jaata | `say` mein ank alag alag likhna |
| `cli.py timings` do baar ek saath chalao to error (`timing0-timing` folder) | Theek nahi kiya; ek ek karke chalao |
| Captions scene ki tasveeron ke peeche chhup jaate the (scene ka `z-index`) | `index.html` mein `isolation: isolate`; purani reel mein captions dobara lagane par |
| Card ke andar ka text card ke kinaare se kat gaya ("5 din"), jaanch ne nahi pakda | `CAST.md` mein niyam; har reel ki tasveer aankh se dekhna |
| Caption 3 line ka ho to upar ke card se takra jaata | Card y 960 se upar khatam ho (`CAST.md`) |
| Text khulne wale animation (`clipPath: inset(0 ...)`) mein y, p, g neeche se kat jaate | `inset(-30px ... -30px ...)` (`CAST.md`) |
| Phone ka card bolne wale ka chehra dhak raha tha | Card chehre ke upar ya bagal mein (`CAST.md`) |
| Bandhe haath ke liye seedha haath ghumaya to kohni nukeeli dikhi | `assets/cast/riya-arms-crossed.svg` (sirf Riya ka hai) |
| Render shuru hone ke baad kiya sudhaar us video mein nahi aata | Pehle sudhaar, phir render |
| Line badalne par purani spelling boli jaati | Line badalte hi uski `say` hat jaati hai |

### Office PC par upgrade set up (23 Dec 2026)

- Ghar wala code GitHub ki zip (`ClipCrop-main`) se office ke folder `C:\Users\orcas\Downloads\ClipCrop-studio\ClipCrop-studio` mein aaya. Kal raat ki zip se milaya: 45 nayi, 34 badli files, koi file gayi nahi. Yahan ki 8 scripts aur unki videos waisi hi hain.
- Ghar ki reels yahan nahi aayi: `data\`, `studio\`, `output\` git mein nahi jaate.
- Desktop ka ClipCrop icon `Downloads\ClipCrop-main` kholta tha (khaali copy). Ab asli folder kholta hai.
- Yahan tests nahi chalaye (ghar par 449 pass, 4 fail). Is PC ke git mein aaj ka kaam commit nahi hai, aur iske purane commit number GitHub se alag hain.

### Hinglish awaaz: robot jaisi aur dheemi (23 Dec 2026, office)

- **Wajah (8 Studio reels naapi):** har line ke baad awaaz service 1-1.7 s chup chhodti hai, yaani reel ka 32-46%. Use dhakne ke liye AI ne kuch reels mein speed +45-50% ki, jisse awaaz dabi hui lagti thi. Aur Roman spelling galat padhi jaati hai.
- **Fix:** Edge awaaz ki chup ab har nayi reel mein kat-ti hai (`tts.make_voice`, style key `tight`). Wahi 4 lines: 13.0 s se 9.2 s. Pehle ye sirf kai awaazon wali reel mein tha.
- Purani Studio reel mein line badalne par uski chup waisi hi rehti hai (`project._remake_voice`), warna baaki scenes chhote hokar animation kat jaati.
- **AI ke niyam (`AGENTS.md`, MCP):** Hinglish mein hamesha `say` (Devanagari), speed +15%, kabhi +20% se upar nahi. "Copy a prompt" ab Hinglish ke liye Hindi awaaz maangta hai (`say` nahi, kyunki shabd ginti galat ho to reel ruk jaati hai).
- Tests: awaaz, MCP, Studio project, `.clcp`: 105 pass. Poora suite nahi chalaya.
- **Rohan ko chunna hai:** `output\voice-samples\` mein 5 namoone (abhi jaisi, Madhur, Andrew, Brian, Prabhat).
- Rohan ko Madhur in fixes ke baad bhi robot lagi (reel d93555d77a): awaaz hi badalni hai. `claude-reel-*.mp3` namoone bhi wahin. Speech engine ne Brian ke shabd Andrew se behtar samjhe.
- Agla kadam, Rohan ke haan par: Gemini TTS (Hindi, muft tier, API key chahiye). Kokoro (PC par, muft) ek Hindi test mein robotic nikla.
- **Make with AI mein Voice ki list** (Listen button ke saath): AI chooses, Madhur, Swara, Brian, Andrew, Ava, Emma. Chuni hui awaaz ClipCrop khud har script mein daalta hai (`CLIPCROP_VOICE`, `library.parse_pasted`), AI kuch bhi likhe. Yaad rehti hai (`ai_voice`). Guy, Prabhat, Neerja list mein nahi: Devanagari par unki awaaz khaali aati hai.
- Tests: aas-paas ke pass. Is PC par bhi ab wahi 3 Settings wale fail hain (Piper install hai), aur Tutorial wala tab jab PC busy ho.
- **Voice ki list mein download ki hui awaazein bhi** (Rohan ne kaha: jo bhi download ho, aa jaaye): list kholte hi `tools\piper\` dekhti hai. Awaaz delete ho jaaye to "AI chooses". Pehle sirf online thi. English wali (Ryan) Hinglish line nahi bol sakti: wahan offline Hindi awaaz lagti hai, wo na ho to online wali (`style.effective`).
- Theek hua: Priyamvada chuni ho aur Pratham install na ho to awaaz chupchaap online ho jaati thi.
- Content plan: Rohan ka apna, coding channel, 28 Dec se 22 Jan, 12 reels (Mon, Wed, Fri): `inbox\content-plan-2027-01.md`. Sab ka ek hi format, Rohan ne 23 Dec ko chuna: pixel game, `docs\studio\pixel-game\README.md` (35 second tak, awaaz 1.2 guna). Pehli reel Two Sum ban gayi (34.6 second): `output\20261223_3dd0e36940.mp4`, project `studio\2026-12-23-3dd0e36940`. Rohan ne dusra style maanga: wahi script pixel game look mein, `output\20261223_7f71183a1b.mp4`, project `studio\2026-12-23-7f71183a1b`, format `docs\studio\pixel-game\README.md`. Rohan ne pixel game chuna. Reel 2 (OTP wait) usi mein bani: `output\20261223_d3e4c955d4.mp4`, project `studio\2026-12-23-d3e4c955d4`, script `docs\studio\pixel-game\otp_wait.py`; Rohan ki raay baaki.
- Studio ka Log: text ab safed (`page.html`), FAILED laal hi hai.

### Installer aur Videos page (23 Dec 2026, office)

- **Installer:** `ClipCrop.bat installer` -> `releases\ClipCrop_Setup_1.0.0.exe` (27 MB). Apna Python saath laata hai, admin nahi maangta, Start menu, desktop icon, `.clcp` double click, uninstall. Banata hai `installer\build.py`, `installer\clipcrop.iss` (naya version: sirf number badhao). Inno Setup `tools\innosetup` mein hai, PC par install nahi.
- Installed app `C:\Users\<naam>\AppData\Local\Programs\ClipCrop` mein, uski reels aur settings `C:\Users\<naam>\ClipCrop` mein. Uninstall par reels rehti hain.
- **Settings → Folders → Bring in an older ClipCrop folder** (`core\bring.py`): purane folder se reels, settings, keys, downloads copy. Purana folder waisa hi rehta hai; dobara dabao to sirf nayi cheezein aati hain.
- **Videos page** (`gui\page_videos.py`, `assets\player.html`): saari bani videos, app ke andar hi chalti hain. Open a video: PC ki koi bhi video. Batch aur New reel ka Play bhi yahin. Edit this reel: reel Studio / New reel mein.
- **Jaancha (sach mein install karke, phir uninstall):** 9 page, player, ek reel, AI ke commands, `pip` se package, 966 MB ka Bring in, Studio reel render, purane par update. Paas ke tests pass; poora suite nahi chalaya. Kisi doosre PC par abhi nahi chalaya.
- Setup file aakhri baar 23 Dec 17:46 par bani, neeche wale Delete fix ke saath. Us aakhri file ko install karke nahi dekha; upar wali jaanch usse pehle ki file par hai.
- Theek hua: `docs\studio` ke andar folder aane se installed app mein AI shuru hi nahi hota tha (`paths.for_the_ai`).
- **Delete:** Batch se delete ki hui Studio reel Studio page par dikhti rehti thi (sirf list se hatti thi). Ab Batch ka delete aur Studio page ka naya bin button dono reel ka `studio\` folder Recycle Bin mein bhejte hain (`StudioPage.remove`, `server.delete`). Bani video `output\` mein rehti hai. Jis reel par AI kaam kar raha ho wo delete nahi hoti. Tests: `tests/test_studio_delete.py`, 5 pass; reel ki ek copy asli preview chalte hue bhi delete karke dekhi.
- Channel ka format ab `inbox\CHANNEL.md` mein (AGENTS.md mein nahi), taaki kisi aur ke ClipCrop mein na jaaye. Installer AI ki files se Rohan ka naam bhi hata deta hai.

### Reel: Claude Backlog Runner (23 Dec 2026, office)

- `studio\2026-12-23-d93555d77a` (34 s, 7 scenes), look Line-Art Cutaway. Script: `inbox\2026-12-23-claude-backlog-runner.json`.
- Poori machine ek 3D model hai: `assets\machine.js`. Har scene ka apna camera aur labels hain. Ban gayi: `output\20261223_d93555d77a.mp4`.

### Reel: voice test, hard Hindi shabd (23 Dec 2026, office)

- `studio\2026-12-23-1dcc6536bb` (31.6 s, 8 scenes), awaaz Pratham. Rohan ne kaha koi animation nahi: har scene ek ruki hui tasveer hai. Music aur sound effects bhi nahi, taaki awaaz saaf sunai de. Script: `inbox\2026-12-23-voice-test-hard-hindi.json`. Ban gayi: `output\20261223_1dcc6536bb.mp4`.
- 17+ akshar ka shabd (Kinkartavyavimoodh) 84 px caption mein screen se bahar jaata hai. Is reel mein `"caption_size": 56` se theek kiya; ClipCrop ka code nahi badla.

### Reel: Git, project ka camera (23 Dec 2026)

- `studio\2026-12-23-e6e3b8e589` (31 s, 8 scenes), look Liminal Found Footage (Rohan ne chuna, isliye pixel game nahi). Awaaz Pratham +42%. Script: `inbox\2026-12-23-git-recording.json`.
- Poora office ek 3D jagah hai: `assets\tape.js` (light aur VHS ka code Lemo-Opuscar ke demo se, MIT). Har scene ka apna camera aur time hai. Ban gayi: `output\20261223_e6e3b8e589.mp4` (18:01).
- Content plan ki 12 reels mein ye nahi hai.

### Edit footage: apni clips do, AI edit kare (24 Dec 2026, office)

Naya alag page. Purane pages aur editor waise hi hain. Design: [docs/specs/2026-12-24-edit-my-footage-design.md](docs/specs/2026-12-24-edit-my-footage-design.md), AI ki guide: `docs\studio\FOOTAGE.md`.

- **Edit my video:** template (8 taiyaar) + music + raw clips. ClipCrop clips naapta hai (hilna, dhundhla, andhera, awaaz) aur music ke beat nikaalta hai; AI sirf ek `edit.json` likhta hai; ClipCrop video banata hai; AI har shot ki tasveer dekh kar sudharta hai.
- **Study a style:** pasand ki video do, AI uske cuts, rhythm, rang aur text samajh kar template bana deta hai.
- **Change it with AI:** bani hui video chuno, likho kya badalna hai.
- **Asli runs:** Antigravity se poora raasta (style seekhna, phir usi template se 14.5 s, 19 shots ki video, 3 minute se kam, khud ek baar sudhari); Claude (Sonnet) se nayi video aur ek badlav. Test clips Wikimedia Commons ki thi, Rohan ki nahi. Namoona: `output\SAMPLE_edit_footage.mp4` (post mat karna: clips doosron ki hain).
- **Asli run mein mili aur theek hui galtiyan:** photo ke baad ke shots gayab ho jaate the; HDR clip zyada dark; title halka aur chhota; Antigravity ka sandbox `AppData` mein likh nahi sakta, isliye working files ab `data\footage` mein; AI ka `progress.md` mein likhna (guide mein mana kiya).
- **Isme nahi hai:** map animation, sound effects, split screen, bolne ke captions, link se reference video (file deni hai).
- **Test nahi hua:** Rohan ke phone ki asli clips (HDR sirf banayi hui clip se), `footage-hear`, poora suite.
- **Study a style ab poochta hai (25 Dec 2026):** video chunne ke baad ek chhoti window: kya study karna hai (cuts, colours, text...) aur apne shabdon mein ek line. Khaali = sab kuch. Asli AI se abhi nahi chalaya.
- **Template dekhna, badalna, hatana (25 Dec 2026):** "View or edit" button ya template par double click (`gui\template_window.py`). Apne template badal aur hata sakte ho; ClipCrop ke 8 taiyaar template badlo to apni copy banti hai. Bani hui videos par asar nahi.
- **Coded reel ka purana path (25 Dec 2026):** `config.yaml` se doosre PC ke path hataye. HyperFrames ab `tools\hyperframes` se milta hai; `hf_reel_v2` project is PC par nahi hai.

## Baaki hai

| # | Kaam | Kyun |
|---|------|------|
| 1 | "Coded reel" page: filhaal rakhna hai | Rohan ne kaha (2026-12-22); baad mein dobara dekhna |
| 2 | Internet sach mein band karke render karna | ek reel ke render mein bahar ka koi connection nahi dikha; internet band karke test nahi hua. 3 purani reels (5ab7c6719b, 607ec8f305, d0231139ac) GSAP internet se leti hain, unhe net chahiye |
| 3 | Doosron ko dene se pehle: code signing (paid), GSAP / Edge voice / Lemo-Opuscar se ijazat poochna, ek khaali PC par installer chalana | [PACKAGING](docs/PACKAGING.md) |
| 4 | Alag reviewer se code review | abhi banane wale ne khud kiya hai |
| 5 | D: backup mein daalna (23-25 Dec ka kaam 25 Dec 2026 ko commit ho gaya, push nahi) | Rohan ke haan par. GitHub par sirf tab jab wo alag se kahe |
| 6 | Setup file se is PC par sach mein install karna | Rohan karega. Uske baad Settings → Folders → Bring in an older ClipCrop folder |
| 7 | 14 purani Studio reels ke folder hatana | Batch se delete ho chuki hain, par folder `studio\` mein hain, isliye Studio mein dikhti hain. Studio page ke bin button se, ya Rohan ke haan par sab ek saath Recycle Bin mein |
| 8 | Poora test suite | office ke 23 Dec wale badlav par sirf paas ke tests chale |
| 9 | 4 purane fail tests theek karna | 3 Settings wale maante hain ki Piper install nahi hai; 1 Tutorial wala PC busy ho to girta hai |
| 11 | "Edit footage" ko Rohan ki asli travel clips se chalana | abhi tak doosron ki clips se hi chala hai |
| 12 | Naya setup file (1.1.0) | 1.0.0 mein "Edit footage" nahi hai. Rohan ke haan par |
| 10 | Reel 3: "90 LeetCode" (1 Jan) | Rohan ki asli kahani chahiye: kitne problems, kya galti thi, kya badla. Wo kahe to pehle Valid Parentheses (4 Jan) |

## Dhyan dene wali baatein

- HyperFrames apna Studio sirf apne hi origin ke frame mein chalne deta hai. Isliye ClipCrop ka server use proxy karta hai: hamare routes `/cc/...` par hain, baaki sab HyperFrames ko jaata hai.
- Claude ke Browser pane mein HyperFrames ka video preview block hota hai (`ERR_BLOCKED_BY_CLIENT`). Asli Edge mein chalta hai.
- Studio ka UI text English mein hi rakhna hai (Rohan ne kaha), chahe plan aur spec mein Hinglish likha ho.
- HyperFrames ka **Share** button kabhi mat dabana (video online chala jaata hai). Telemetry band hai (`HYPERFRAMES_NO_TELEMETRY=1`).
- Test reels: `studio\2026-12-22-d0231139ac\` (API), `studio\2026-12-22-607ec8f305\` (cookie) aur unki `output\` files.
- **Sab local rakhna hai (Rohan ne kaha, 2026-12-22):** GitHub par kuch nahi daalna, push nahi karna. Commit sirf jab Rohan kahe (pehla: 23 Dec 2026, isi PC par), aur usme Claude ka naam nahi. Kaam ka hisaab sirf is file mein likhna hai. **23 Dec 2026:** Rohan ne software push karne ko kaha (videos nahi): GitHub ki nayi branch `studio-2026-12-23`, ek hi commit mein, wahan ki `studio` branch ke upar. Aage bhi push sirf jab Rohan kahe; repo public hai.
- Test script mein `paths.OUTPUT` badalna kaafi nahi: `config.load_config()` use wapas asli `output\` kar deta hai. `paths.apply` bhi band karo.
- HyperFrames 0.10.59 par hi rakhna: `editor\` isi version se bana hai.
- Tests: `.venv\Scripts\python -m pytest -q`. Poora suite aakhri baar ghar par chala (23 Dec): 449 pass, 4 fail ("Baaki hai" ka number 9). Uske baad office mein sirf paas ke tests.
- **Screen par kuch nahi kholna (Rohan ne kaha, 2026-12-22):** koi reel, folder ya window apne aap mat kholo ya chalao. Sirf file ka path batao.
