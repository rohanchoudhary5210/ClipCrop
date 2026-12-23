# The people in Rohan's dialogue reels

Same person, same drawing, same voice in every reel. Copy `assets\cast\` into the project as `assets\cast\` and use those pictures; don't
draw them again or recolour them. Everything else (place, props, phone screens, colours, camera) is yours.

| Who | What they are like | voice | pitch |
|---|---|---|---|
| bunty | Funny, in a hurry, always caught out. Yellow T-shirt, backpack | hi-IN-MadhurNeural | 18 |
| meera | Calm, knows the answer. Glasses, bun, teal kurta | hi-IN-SwaraNeural | 0 |
| dukaandaar | Shopkeeper, dry, unbothered. Moustache, maroon vest | hi-IN-MadhurNeural | -22 |
| delivery | Smiles too much, in a hurry. Orange cap | hi-IN-MadhurNeural | -14 |
| riya | Bunty's friend, hurt and sharp. Bob, pink top, hoops | hi-IN-SwaraNeural | 28 |

## Put one together

Every picture is 600x900 and fits exactly on the others. From back to front:

```html
<div class="bunty-0 person">                       <!-- place, size and entrance go here -->
  <img class="layer" src="assets/cast/bunty-body.svg">   <!-- meera and riya: <name>-back.svg before it -->
  <img class="layer" src="assets/cast/bunty-arm-down.svg"> <!-- or -arm-up.svg: a raised finger -->
  <div class="bunty-0-head layer">                 <!-- nods and tilts; transform-origin: 300px 420px -->
    <img class="layer" src="assets/cast/bunty-head.svg">
    <img class="layer" src="assets/cast/eyes-open.svg">    <!-- open left right blink shock angry worried -->
    <img class="bunty-0-shut layer" src="assets/cast/mouth-shut.svg">   <!-- resting: shut smile sad -->
    <img class="bunty-0-talk layer" src="assets/cast/mouth-open.svg">   <!-- talking: open small wide -->
  </div>                                           <!-- meera, dukaandaar, delivery: <name>-top.svg last, inside the head -->
</div>
```

`.person { position: absolute; width: 600px; height: 900px } .layer { position: absolute; left: 0; top: 0; width: 600px; height: 900px }`
Make a person bigger or smaller with `scale` on `.person`. `scaleX: -1` turns them round.

## Talking

- **Only the one whose line it is moves their mouth**, with the words of `timings.json`: for every word
  `tl.set('… .bunty-0-talk', {opacity: 1}, at)` and `tl.set('… .bunty-0-shut', {opacity: 0}, at)`, and the other way round at the word's
  `end` less 0.05 s. Start with talk at opacity 0. A long word (over 0.35 s) opens twice.
- The one who talks is the biggest thing on screen and leans or nods on the important word. The others listen: eyes on the speaker,
  a blink, a change of face when it lands.
- One place for the whole reel, so cuts feel like a camera: close on the speaker, both together, close on the phone or the thing they
  talk about. Never the same framing three times in a row.
- A card with `overflow: hidden` cuts what doesn't fit, and the check says nothing: add up the heights inside it, and look at its
  bottom and side edges in the pictures.
- Captions can be three lines high, y 960 to 1250: cards and their shadows end above 960.
- Text wiped in with `clipPath` needs `inset(-30px 100% -30px 0px)`: with 0 the tails of y, p and g are cut.
- Nothing covers the face of the one who talks. Riya's folded arms: `riya-arms-crossed.svg` in place of her arm layers; don't turn
  `arm-down` to fold arms, its shoulder end sticks out.
- Show what they mean as a thing between them (the 500 note stuck halfway, the key), not as a sentence on a card.
