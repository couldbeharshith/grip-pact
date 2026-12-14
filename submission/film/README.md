# GripPact • The handoff

[1080p MP4](../../console/GripPact.mp4) · [Thumbnail](../../console/film/cover.jpg) · [Chapter guide](../DEVPOST.md#demo-guide)

Run `python testbed/server.py` from the checkout and open [the player](http://127.0.0.1:3000/demo.html). The player works offline. Choose **Replay broker crash** to explore recordings or connect the [guest](../../docs/QNX.md) to launch new experiments.

## Footage and measurements

The opening uses the lab's Three.js model and the 310 ms leak onset, 45 ms sensor delay case. Gravity is modeled for a loss of support. Recovery actions and readings are simulated. The music and sound effects are synthesized in score.cjs. English annotations carry the story without narration.

At 00:40 and 01:07 the film sequences screenshots taken directly in the viewer while stepping through two new QNX 8.0.0 results. The original responses and guest identity are in [runs.json](../../console/film/runs.json). The screen time is slowed for legibility. Only the numbers shown in the trace are measured guest times. The watchdog diagram illustrates the requested pulse cadence. The separate crash test uses the [broker log](../../console/evidence/broker.txt). The grid comes from [sweep.c](../../src/sweep.c). The 01:31 shot shows a fresh target recomputation matching that grid.

The last three chapters summarize the [two-clock trials](../../commission/LINK.md), [paired fleet trials](../../docs/ISOLATION.md) and [medium-motion study](../../commission/README.md). The illustrated timelines use rounded values. Update director.js when replacing these measurements.

## Rebuild on Windows

No dependencies beyond Python are needed to watch locally. Rendering requires Chrome with WebGL 2, Node.js with playwright-core resolvable from the scripts, and FFmpeg on PATH. Set CHROME or FFMPEG to override their locations. From the checkout, start the lab in one terminal. Use another for these commands.

```powershell
New-Item -Force -ItemType Directory build | Out-Null
node submission/film/render.cjs --check
node submission/film/render.cjs
node submission/film/score.cjs
ffmpeg -y -f s16le -ar 48000 -ac 2 -i build/score.pcm -c:a aac -b:a 144k build/score.m4a
ffmpeg -y -i build/picture.mp4 -i build/score.m4a -c copy -movflags +faststart -metadata 'title=GripPact | The handoff' console/GripPact.mp4
node submission/film/test.cjs
```

The check step writes a frame sampler to build/check.png and refreshes the cover. To replace the saved fault recordings, first run the lab with the gp-local guest and then run `node submission/film/capture.cjs`. This overwrites the images and raw responses in console/film. Review timings, paths, and text before rendering a new cut.
