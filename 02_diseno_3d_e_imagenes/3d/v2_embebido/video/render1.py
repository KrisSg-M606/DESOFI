import sys, video
nombre = sys.argv[1]
for n, fn, dur in video.ESCENAS:
    if n == nombre:
        video.render_escena(n, fn, dur)
