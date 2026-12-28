import cv2, time

combos = [("MSMF", cv2.CAP_MSMF), ("DSHOW", cv2.CAP_DSHOW), ("DEFAULT", cv2.CAP_ANY)]

for name, be in combos:
    cap = cv2.VideoCapture(0, be)
    if not cap.isOpened():
        print(name, "باز نشد"); continue
    print(f"{name}: باز شد. ۳ ثانیه صبر کن... (ESC = بعدی)")
    t = time.time()
    while True:
        ok, f = cap.read()
        if not ok: continue
        if time.time() - t > 3:
            cv2.imshow(name, f)
            if cv2.waitKey(1) == 27: break
    cap.release()
    cv2.destroyAllWindows()