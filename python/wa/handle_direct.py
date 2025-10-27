try:
    import directio
except ImportError as e:
    pass

if "directio" in  list(globals().keys()):
    open = directio.open
else:
    import io
    open = io.open

