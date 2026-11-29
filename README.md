# village-silent

Procedural Blender short rendered on GitHub Actions. `make_video.py` builds the whole scene in code
(no asset downloads) and renders a frame range; `encode.py` grades and encodes the MP4.

Run: Actions -> render-village -> Run workflow. Twenty parallel jobs render strided chunks of the
990 frames, the merge job collects them and publishes `village_silent.mp4` to the `latest` release.
