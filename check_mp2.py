import mediapipe as mp
print("Version:", mp.__version__)
print("Has solutions:", hasattr(mp, 'solutions'))
print("Dir:", [x for x in dir(mp) if not x.startswith('_') and x[0].islower()][:15])
