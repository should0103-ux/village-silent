# Grade + encode the merged frames into the final 1080x1920 MP4.
# usage: python3 encode.py <frames_dir> <out.mp4> [fps] [captions.ass]
import sys, os, subprocess
src, dst = sys.argv[1], sys.argv[2]
fps = sys.argv[3] if len(sys.argv) > 3 else "24"
ass = sys.argv[4] if len(sys.argv) > 4 else None
W, H = 1080, 1920
jpg_first = os.path.join(src, "k_0001.jpg")
frame_pattern = os.path.join(src, "k_%04d.jpg" if os.path.exists(jpg_first) else "k_%04d.png")
fc = (f"[0:v]scale={W}:{H}:flags=lanczos,format=rgb24,split=3[a][b][c];"
      "[c]gblur=sigma=1.6[soft];"
      "[b]lutyuv=y='if(gt(val,170),val,0)',gblur=sigma=24[glow];"
      "[a][soft]blend=all_mode=normal:all_opacity=0.30[s1];"
      "[s1][glow]blend=all_mode=screen:all_opacity=0.40[s2];"
      "[s2]vignette=angle=PI/8.0,eq=brightness=0.02:gamma=1.02[s3];"
      "[s3]noise=alls=6:allf=t+u,unsharp=5:5:0.4[v]")
maps = "[v]"
if ass and os.path.exists(ass):
    fc += f";[v]ass={os.path.abspath(ass)}[v2]"
    maps = "[v2]"
cmd = ["ffmpeg", "-y", "-framerate", fps, "-i", frame_pattern,
       "-filter_complex", fc, "-map", maps, "-c:v", "libx264", "-pix_fmt", "yuv420p",
       "-crf", "17", "-preset", "slow", "-movflags", "+faststart", dst]
print(" ".join(cmd)); subprocess.run(cmd, check=True)
print("WROTE", dst, os.path.getsize(dst), "bytes")
