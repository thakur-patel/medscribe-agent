# Sample conversations with audio

Files here are copied to the root of the built web app (`/samples/...`). All are synthetic.

| File | What it is |
|---|---|
| `price-of-development.mp3` | Calm voice recording (about 3 min) of a condensed "The Price of Development" consultation, cut to fit a 15-minute presentation |
| `price-of-development-followup.json` | A text-only follow-up visit (13 lines, no audio, no timings): the same student a week later. The doctor has examined them and prescribes cetirizine 10 mg and a saline nasal spray. One tablet detail is said in a later doctor line, so the repair agent has something to fix. The clinical content is synthetic, is not medical advice and has not been reviewed by a clinician |
| `price-of-development.json` | The same conversation as lines: `id`, `speaker`, `text`, `start`, `end` (seconds). The app uses `start` and `end` to write each line out as it is spoken |

## How they were made

With the `audio-synth` tool (the `calm` preset: no noise, speech 20% faster than the engine default, 0.3 to 0.5 s pauses; voices `en-IN-PrabhatNeural` for the doctor and `en-IN-NeerjaNeural` for the patient):

```bash
uv run audio-synth one samples/price_of_development_short_en.json --language en --preset calm \
  --speed-offset 20 --pause-min 0.3 --pause-max 0.5 --seed 1 --sample-rate 24000
ffmpeg -i output/price_of_development_short_en/en__calm-<hash>__s1/audio.wav -af loudnorm=I=-18:TP=-2:LRA=7 \
  -ac 1 -ar 24000 -c:a libmp3lame -b:a 56k price-of-development.mp3
```

The JSON is `ground_truth.json` from the same run, reduced to `id`, `speaker`, `text`, `start` and `end`.

## Replacing the sample

Replace the `.mp3` and `.json` here (keep the names, or change `SAMPLE` in `web/src/samples.ts`). Demo mode (no API key) answers from scripted files in `configs/demo_offline/`, matched by a hash of the line texts. The two built-in samples have one each. Any other conversation gets a fixed fever sample, so it can only be drafted for real with `OPENROUTER_API_KEY` set. If you change a sample's wording, update the `fingerprint` in its scenario file (a test checks they match).
