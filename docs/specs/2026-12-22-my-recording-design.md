# My recording: Rohan's own voice and face in a Studio reel

**Why:** AI reels look faceless. Rohan wants people to see and hear him, so they connect with him.

**What he does:** picks one phone video of himself talking (or only audio) per reel, and presses Make with AI.

**Approaches**
- *Record first (chosen):* ClipCrop hears the recording, the AI builds scenes on his own words. Real voice, real lips, no AI label.
- *Script first:* the AI writes, stops, and waits for him to record. Every reel would wait halfway.
- *Voice clone + lip sync:* slow on 4 GB, soft mouth, needs Instagram's AI label. Not now.

**How it works**
1. "Make reels with AI" has a switch: *AI voice* or *My face and voice*. The second asks for the recording and always
   makes a Studio reel. One recording = one reel.
2. ClipCrop transcribes it on this PC and puts the words in the AI's request. Only text goes to the AI, not the file.
3. `studio-prepare` cuts his takes (the last one of a repeated line), makes `voice.wav` and `face.mp4`, both in step.
4. His face changes place from scene to scene: full screen behind the scene, the lower half, or a card in the corner. The
   AI chooses (`style.face`, one per part); without a choice it is full at both ends and half / corner between. These are
   plain video clips in `index.html`, so the editor moves, resizes and hides them as it does any clip.

5. Umms and long pauses are cut (`core/raw/tidy.py`). Whisper is asked to write umms down, and says which sound is one; the
   loudness of the recording says where to cut, because Whisper hides a pause inside the next word. A cut is only made in
   a quiet moment, so an umm that runs into a word stays. A checkbox turns it off (`raw_tidy`). Screen recordings keep their pauses:
   there may be something to look at.

**Not included:** changes to the editor; a Face on/off button (the editor's eye icon does it); changing a line or the
length of a scene in these reels (the words come from the recording). Reels without a recording stay exactly as they are.
