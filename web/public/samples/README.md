# Sample conversations with audio

Files here are copied to the root of the built web app (`/samples/...`). Both are synthetic.

| File | What it is |
|---|---|
| `price-of-development.mp3` | Calm voice recording (about 3 min) of a condensed "The Price of Development" consultation, cut to fit a 15-minute presentation |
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

## Adding another sample

Put the `.mp3` and `.json` here, then add an entry to `SAMPLES` in `web/src/samples.ts`. Set `needsAI: true` unless `configs/demo_offline_fever.json` fits the conversation, because demo mode (no API key) always returns the fever result.

The full 7 min 45 s version of the conversation is in `audio-synth/samples/price_of_development_en.json`.
