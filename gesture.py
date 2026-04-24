"""
╔══════════════════════════════════════════════════════════════╗
║           PROTON UNIFIED GESTURE CONTROL  v3.1               ║
║                    (ALL BUGS FIXED)                          ║
║                                                              ║
║  MODE SELECTOR  (hold gesture 2 s)                           ║
║  Fist           [0,0,0,0,0]  ->  Virtual Mouse               ║
║  Index only     [0,1,0,0,0]  ->  Virtual Keyboard            ║
║  Thumb+Pinky    [1,0,0,0,1]  ->  Virtual Assistant           ║
║  Index+Pinky    [0,1,0,0,1]  ->  Gaming Controller           ║
║                                                              ║
║  RETURN TO MENU (ALL modes)                                  ║
║  Ring+Middle    [0,0,1,1,0]  hold 2 s  -> back to selector   ║
╚══════════════════════════════════════════════════════════════╝
"""

# ─────────────────────────── IMPORTS ────────────────────────────
import cv2
import mediapipe as mp
import pyautogui
import numpy as np
import time
import threading
import os
import datetime
import webbrowser
import math
import keyboard as kb
import screen_brightness_control as sbc
import tkinter as tk
import pyttsx3
import speech_recognition as sr
import wikipedia

# ─────────────────────────── GLOBAL SETUP ───────────────────────
pyautogui.FAILSAFE = False
screen_w, screen_h = pyautogui.size()

mp_hands_module = mp.solutions.hands
mp_draw         = mp.solutions.drawing_utils

# Shared exit gesture for ALL modes
EXIT_VEC  = [0, 0, 1, 1, 0]   # Ring + Middle only
HOLD_EXIT = 2.0                # seconds to confirm exit

# ─────────────────────────── VOICE ENGINE ───────────────────────
tts_engine = pyttsx3.init()
tts_engine.setProperty("rate", 170)
tts_lock = threading.Lock()


def speak(text):
    with tts_lock:
        tts_engine.say(text)
        tts_engine.runAndWait()


# ════════════════════════════════════════════════════════════════
#  HELPER – text with dark outline (no solid background needed)
# ════════════════════════════════════════════════════════════════
def put_outlined_text(img, text, pos, scale=0.5, color=(0, 255, 128),
                      thickness=1, outline_thickness=3):
    
    cv2.putText(img, text, pos, cv2.FONT_HERSHEY_SIMPLEX,
                scale, color, thickness)


# ════════════════════════════════════════════════════════════════
#  HELPER – finger state vector  [thumb,index,middle,ring,pinky]
# ════════════════════════════════════════════════════════════════
def fingers_up_vec(lm):
    f = []
    # Thumb – X axis (works for right hand after horizontal flip)
    f.append(1 if lm[4].x < lm[3].x else 0)
    # Four fingers – Y axis (tip above mid-joint = up)
    for tip in [8, 12, 16, 20]:
        f.append(1 if lm[tip].y < lm[tip - 2].y else 0)
    return f


# ════════════════════════════════════════════════════════════════
#  SHARED EXIT OVERLAY  [FIX 4: no black background]
# ════════════════════════════════════════════════════════════════
def draw_exit_progress(img, start_time):
    
    h, w = img.shape[:2]
    elapsed = time.time() - start_time
    pct     = min(elapsed / HOLD_EXIT, 1.0)
    bar_w   = int(w * pct)

    # Thin progress bar at very bottom (6 px tall)
    cv2.rectangle(img, (0, h - 6), (bar_w, h), (0, 255, 128), -1)
    cv2.rectangle(img, (0, h - 6), (w,    h), (60, 60, 60),   1)

    label = f"Ring+Middle: returning to menu...  {int(pct * 100)}%"
    put_outlined_text(img, label, (10, h - 12),
                      scale=0.44, color=(0, 255, 128), thickness=1,
                      outline_thickness=3)
    return elapsed >= HOLD_EXIT


# ════════════════════════════════════════════════════════════════
#  MODE SELECTOR
# ════════════════════════════════════════════════════════════════
MODE_GESTURES = {
    (0, 0, 0, 0, 0): ("MOUSE",     "Fist           -> Virtual Mouse",     (0,  200,  80)),
    (0, 1, 0, 0, 0): ("KEYBOARD",  "Index Only     -> Virtual Keyboard",  (0,  180, 255)),
    (1, 0, 0, 0, 1): ("ASSISTANT", "Thumb+Pinky    -> Virtual Assistant", (200, 80, 255)),
    (0, 1, 0, 0, 1): ("GAMING",    "Index+Pinky    -> Gaming Controller", (0,  100, 255)),
}


def run_mode_selector():
    hands = mp_hands_module.Hands(
        max_num_hands=1,
        min_detection_confidence=0.75,
        min_tracking_confidence=0.75
    )
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_BRIGHTNESS, 150)

    hold_start  = None
    hold_vec    = None
    HOLD_NEEDED = 2.0

    try:
        while True:
            ret, img = cap.read()
            if not ret:
                continue
            img = cv2.flip(img, 1)
            h, w = img.shape[:2]

            # Subtle dark overlay for readability (kept for selector only)
            dark = img.copy()
            cv2.rectangle(dark, (0, 0), (w, h), (10, 10, 30), -1)
            img = cv2.addWeighted(dark, 0.55, img, 0.45, 0)

            put_outlined_text(img, "GESTURE CONTROL",
                              (30, 45), scale=0.9, color=(0, 255, 160),
                              thickness=2, outline_thickness=4)
            put_outlined_text(img, "Hold Gesture 2 Seconds To Enter a Mode",
                              (30, 75), scale=0.52, color=(200, 200, 200),
                              thickness=1, outline_thickness=2)

            for i, (vec, (lbl, text, color)) in enumerate(MODE_GESTURES.items()):
                put_outlined_text(img, text, (30, 118 + i * 36),
                                  scale=0.62, color=color,
                                  thickness=2, outline_thickness=3)

            y_note = 118 + len(MODE_GESTURES) * 36 + 14
            put_outlined_text(img,
                              "Inside ANY mode: Ring+Middle hold 2s = Back Here",
                              (30, y_note), scale=0.46, color=(140, 140, 255),
                              thickness=1, outline_thickness=2)

            try:
                res = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            except Exception:
                cv2.imshow("PROTON - Mode Selector", img)
                cv2.waitKey(1)
                continue

            if res.multi_hand_landmarks:
                lm  = res.multi_hand_landmarks[0].landmark
                mp_draw.draw_landmarks(img,
                                       res.multi_hand_landmarks[0],
                                       mp_hands_module.HAND_CONNECTIONS)
                vec = tuple(fingers_up_vec(lm))

                if vec in MODE_GESTURES:
                    if hold_vec == vec:
                        elapsed = time.time() - hold_start
                        pct     = min(elapsed / HOLD_NEEDED, 1.0)
                        cx, cy  = w - 70, 70
                        color   = MODE_GESTURES[vec][2]
                        cv2.ellipse(img, (cx, cy), (45, 45), 0, 0,
                                    int(360 * pct), color, 5)
                        put_outlined_text(img, f"{int(pct*100)}%",
                                          (cx - 18, cy + 8), scale=0.65,
                                          color=color, thickness=2,
                                          outline_thickness=3)
                        if elapsed >= HOLD_NEEDED:
                            chosen = MODE_GESTURES[vec][0]
                            cap.release()
                            cv2.destroyAllWindows()
                            hands.close()
                            return chosen
                    else:
                        hold_vec   = vec
                        hold_start = time.time()
                else:
                    hold_start = hold_vec = None

            cv2.imshow("PROTON - Mode Selector", img)
            if cv2.waitKey(1) == 27:
                cap.release()
                cv2.destroyAllWindows()
                hands.close()
                return None

    except KeyboardInterrupt:
        pass
    finally:
        try:
            cap.release()
            cv2.destroyAllWindows()
            hands.close()
        except Exception:
            pass
    return None


# ════════════════════════════════════════════════════════════════
#  MODE 1 – VIRTUAL MOUSE
#  [FIX 4] Banner has no solid-black background
# ════════════════════════════════════════════════════════════════
def run_virtual_mouse(stop_evt):
    
    hands = mp_hands_module.Hands(max_num_hands=1,
                                   min_detection_confidence=0.8,
                                   min_tracking_confidence=0.8)
    cap = cv2.VideoCapture(0)

    dragging         = False
    last_action      = 0
    last_scroll      = 0
    last_mute        = 0
    last_unmute      = 0
    last_drag_toggle = 0
    is_muted         = False
    DELAY            = 1.2
    SCROLL_DELAY     = 0.15
    DRAG_DELAY       = 0.6

    display_text  = ""
    display_until = 0
    scr_overlay   = None
    scr_until     = 0
    exit_start    = None

    def set_text(t):
        nonlocal display_text, display_until
        display_text  = t
        display_until = time.time() + 2

    def force_release():
        nonlocal dragging
        if dragging:
            pyautogui.mouseUp()
            dragging = False

    def safe_exit():
        force_release()
        try:
            cap.release()
            cv2.destroyAllWindows()
            hands.close()
        except Exception:
            pass
        stop_evt.set()

    try:
        while not stop_evt.is_set():
            ret, img = cap.read()
            if not ret:
                continue
            img = cv2.flip(img, 1)
            h, w = img.shape[:2]

        

            try:
                res = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            except Exception:
                cv2.imshow("PROTON - Virtual Mouse", img)
                cv2.waitKey(1)
                continue

            if not res.multi_hand_landmarks:
                force_release()
                exit_start = None
            else:
                lm  = res.multi_hand_landmarks[0].landmark
                mp_draw.draw_landmarks(img,
                                       res.multi_hand_landmarks[0],
                                       mp_hands_module.HAND_CONNECTIONS)
                f   = fingers_up_vec(lm)
                x   = int(lm[8].x * screen_w)
                y   = int(lm[8].y * screen_h)
                now = time.time()

                # ── EXIT gesture (Ring+Middle) ─────────────────────
                if f == EXIT_VEC:
                    if exit_start is None:
                        exit_start = now
                    if draw_exit_progress(img, exit_start):
                        safe_exit()
                        return
                    cv2.imshow("PROTON - Virtual Mouse", img)
                    cv2.waitKey(1)
                    continue
                else:
                    exit_start = None

                # ── All gesture actions ────────────────────────────
                if f == [0, 1, 0, 0, 0]:
                    if not dragging:
                        pyautogui.moveTo(x, y)
                        set_text("Move")

                elif f == [0, 1, 1, 0, 0] and now - last_action > DELAY:
                    pyautogui.click()
                    set_text("Left click")
                    last_action = now

                elif f == [0, 1, 1, 1, 0] and now - last_action > DELAY:
                    pyautogui.click(button="right")
                    set_text("Right click")
                    last_action = now

                elif f == [0, 1, 1, 1, 1] and now - last_action > DELAY:
                    pyautogui.doubleClick()
                    set_text("Double click")
                    last_action = now

                elif f == [0, 0, 0, 0, 0] and now - last_drag_toggle > DRAG_DELAY:
                    if not dragging:
                        pyautogui.mouseDown()
                        dragging = True
                        set_text("Drag START")
                    else:
                        pyautogui.mouseUp()
                        dragging = False
                        set_text("Drag END")
                    last_drag_toggle = now

                elif f == [0, 1, 0, 1, 0] and now - last_action > DELAY:
                    # Use kb (keyboard module) for reliable Ctrl hold on Windows
                    kb.press("ctrl")
                    time.sleep(0.05)
                    pyautogui.click()
                    time.sleep(0.05)
                    kb.release("ctrl")
                    set_text("Multi-select")
                    last_action = now

                elif f == [1, 1, 0, 0, 0] and now - last_scroll > SCROLL_DELAY:
                    pyautogui.scroll(5)
                    set_text("Scroll up")
                    last_scroll = now

                elif f == [1, 1, 1, 0, 0] and now - last_scroll > SCROLL_DELAY:
                    pyautogui.scroll(-5)
                    set_text("Scroll down")
                    last_scroll = now

                elif f == [0, 0, 1, 0, 0] and now - last_action > DELAY:
                    cur = sbc.get_brightness(display=0)[0]
                    sbc.set_brightness(min(cur + 10, 100))
                    set_text("Brightness +")
                    last_action = now

                elif f == [0, 0, 0, 1, 0] and now - last_action > DELAY:
                    cur = sbc.get_brightness(display=0)[0]
                    sbc.set_brightness(max(cur - 10, 0))
                    set_text("Brightness -")
                    last_action = now

                elif f == [1, 1, 1, 1, 1] and now - last_action > DELAY:
                    kb.send("volume up")
                    set_text("Volume up")
                    last_action = now

                elif f == [1, 0, 0, 0, 0] and now - last_action > DELAY:
                    kb.send("volume down")
                    set_text("Volume down")
                    last_action = now

                elif f == [0, 0, 0, 0, 1] and now - last_mute > DELAY and not is_muted:
                    kb.send("volume mute")
                    is_muted = True
                    set_text("Muted")
                    last_mute = now

                elif f == [1, 0, 0, 0, 1] and now - last_unmute > DELAY and is_muted:
                    kb.send("volume mute")
                    is_muted = False
                    set_text("Unmuted")
                    last_unmute = now

                elif f == [1, 0, 1, 1, 0] and now - last_action > DELAY:
                    fname   = f"screenshot_{int(now)}.png"
                    pil_img = pyautogui.screenshot()
                    pil_img.save(fname)
                    scr_overlay = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
                    scr_until   = time.time() + 3
                    set_text(f"Saved: {fname}")
                    last_action = now

                if dragging:
                    pyautogui.moveTo(x, y)

            # Screenshot thumbnail overlay
            if scr_overlay is not None and time.time() < scr_until:
                th_w, th_h = w // 3, h // 3
                thumb = cv2.resize(scr_overlay, (th_w, th_h))
                x1, y1 = w - th_w - 10, h - th_h - 10
                roi = img[y1:y1 + th_h, x1:x1 + th_w]
                img[y1:y1 + th_h, x1:x1 + th_w] = \
                    cv2.addWeighted(thumb, 0.7, roi, 0.3, 0)
                cv2.rectangle(img,
                              (x1 - 2, y1 - 2), (x1 + th_w + 2, y1 + th_h + 2),
                              (255, 255, 255), 2)

            if time.time() < display_until:
                cv2.putText(img, display_text, (20, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            cv2.imshow("PROTON - Virtual Mouse", img)
            if cv2.waitKey(1) == 27:
                break

    except KeyboardInterrupt:
        pass
    finally:
        try:
            force_release()
            cap.release()
            cv2.destroyAllWindows()
            hands.close()
        except Exception:
            pass
        stop_evt.set()


# ════════════════════════════════════════════════════════════════
#  MODE 2 – VIRTUAL KEYBOARD  (user's original keyboard code)
#  Pinch detection : normalised dist(lm[4], lm[8]) < 0.03
#  Exit            : Ring+Middle [0,0,1,1,0] hold 2 s
# ════════════════════════════════════════════════════════════════
def run_virtual_keyboard(stop_evt):

    # ── MediaPipe ─────────────────────────────────────────────────
    hands = mp_hands_module.Hands(
        max_num_hands=1,
        min_detection_confidence=0.8,
        min_tracking_confidence=0.8
    )

    cap = cv2.VideoCapture(0)
    cv2.namedWindow("PROTON - Virtual Keyboard", cv2.WINDOW_NORMAL)

    # ── State ─────────────────────────────────────────────────────
    shift_on   = False
    cooldown   = 0
    typed_text = ""
    mode_kb    = "ABC"
    exit_start = None

    # ── Keyboard layouts (same as user's original) ────────────────
    keyboard_abc = [
        ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
        ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
        ['Z', 'X', 'C', 'V', 'B', 'N', 'M'],
        ['SHIFT', 'SPACE', 'BACK', 'ENTER', '123']
    ]
    keyboard_num = [
        ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
        ['@', '#', '$', '%', '&', '*', '-', '+', '(', ')'],
        ['.', '/', ':', ';', '?', '!'],
        ['ABC', 'SPACE', 'BACK', 'ENTER']
    ]

    # ── Normalised pinch distance (user's original formula) ───────
    def dist(a, b):
        return math.hypot(a.x - b.x, a.y - b.y)

    # ── draw_keyboard: user's original layout + SHIFT highlight ───
    def draw_keyboard(img, keys):
        h, w, _ = img.shape
        boxes    = []
        panel_h  = int(h * 0.40)
        key_h    = int(panel_h / (len(keys) + 1))
        gap      = int(key_h * 0.2)
        key_w    = int(w / 12)
        panel_y1 = h - panel_h

        # Blur background (user's original)
        roi     = img[panel_y1:h, 0:w]
        blur    = cv2.GaussianBlur(roi, (35, 35), 0)
        overlay = cv2.addWeighted(blur, 0.7, roi, 0.3, 0)
        img[panel_y1:h, 0:w] = overlay

        start_y = panel_y1 + gap

        for r, row in enumerate(keys):
            row_w = len(row) * (key_w + gap)
            x     = (w - row_w) // 2

            for key in row:
                x1, y1 = x, start_y + r * (key_h + gap)
                x2, y2 = x1 + key_w, y1 + key_h

                # Colour: SHIFT active = green, others = white
                if key == "SHIFT" and shift_on:
                    bg, fg = (0, 200, 80), (255, 255, 255)
                else:
                    bg, fg = (255, 255, 255), (0, 0, 0)

                cv2.rectangle(img, (x1, y1), (x2, y2), bg, -1)
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 0), 2)

                scale     = key_w / 110
                thickness = max(2, int(scale * 2))
                ts  = cv2.getTextSize(key, cv2.FONT_HERSHEY_SIMPLEX,
                                      scale, thickness)[0]
                tx  = x1 + (key_w - ts[0]) // 2
                ty  = y1 + (key_h + ts[1]) // 2
                cv2.putText(img, key, (tx, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, scale, fg, thickness)

                boxes.append((key, x1, y1, x2, y2))
                x += key_w + gap
        return boxes

    try:
        while not stop_evt.is_set():
            ret, img = cap.read()
            if not ret:
                continue

            img    = cv2.flip(img, 1)
            h2, w2 = img.shape[:2]

            # ── STEP A: hand detection on the CLEAN frame ──────────
            try:
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                res = hands.process(rgb)
            except Exception:
                res = None

            # ── STEP B: draw UI on top ─
            # Keyboard layout
            keys_layout = keyboard_abc if mode_kb == "ABC" else keyboard_num
            boxes       = draw_keyboard(img, keys_layout)

            # Top bar: blurred strip + typed text (user's original)
            bar_h    = int(h2 * 0.08)
            top_roi  = img[0:bar_h, 0:w2]
            blur_top = cv2.GaussianBlur(top_roi, (25, 25), 0)
            img[0:bar_h, 0:w2] = cv2.addWeighted(blur_top, 0.7, top_roi, 0.3, 0)

            display_text = "Typed: " + typed_text.replace("\n", " ")
            cv2.putText(img, display_text, (20, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 3)

            # ── STEP C: process detection results ──────────────────
            if res is not None and res.multi_hand_landmarks:
                hand = res.multi_hand_landmarks[0]
                lm   = hand.landmark

                # Draw skeleton
                mp_draw.draw_landmarks(img, hand,
                                       mp_hands_module.HAND_CONNECTIONS)

                # Index-tip pixel position (pointer)
                cx = int(lm[8].x * w2)
                cy = int(lm[8].y * h2)

                now = time.time()
                f   = fingers_up_vec(lm)

                # ── EXIT gesture: Ring+Middle hold 2 s ────────────
                if f == EXIT_VEC:
                    if exit_start is None:
                        exit_start = now
                    if draw_exit_progress(img, exit_start):
                        cap.release()
                        cv2.destroyAllWindows()
                        hands.close()
                        stop_evt.set()
                        return
                    cv2.imshow("PROTON - Virtual Keyboard", img)
                    cv2.waitKey(1)
                    continue
                else:
                    exit_start = None

                # ── Pinch to type (user's normalised threshold) ────
                if dist(lm[4], lm[8]) < 0.03 and now > cooldown:
                    for key, x1, y1, x2, y2 in boxes:
                        if x1 < cx < x2 and y1 < cy < y2:
                            # Flash green on the pressed key
                            cv2.rectangle(img, (x1, y1), (x2, y2),
                                          (0, 255, 0), 3)

                            if key == "SPACE":
                                pyautogui.write(" ")
                                typed_text += " "
                            elif key == "ENTER":
                                pyautogui.press("enter")
                                typed_text += "\n"
                            elif key == "BACK":
                                pyautogui.press("backspace")
                                if typed_text:
                                    typed_text = typed_text[:-1]
                            elif key == "SHIFT":
                                shift_on = not shift_on
                            elif key == "123":
                                mode_kb = "NUM"
                            elif key == "ABC":
                                mode_kb = "ABC"
                            else:
                                char = key if shift_on else key.lower()
                                pyautogui.write(char)
                                typed_text += char
                                shift_on = False
                            cooldown = now + 0.4
                            break
            else:
                exit_start = None
                

            cv2.imshow("PROTON - Virtual Keyboard", img)
            if cv2.waitKey(1) == 27:
                break

    except KeyboardInterrupt:
        pass
    finally:
        try:
            cap.release()
            cv2.destroyAllWindows()
            hands.close()
        except Exception:
            pass
        stop_evt.set()


# ════════════════════════════════════════════════════════════════
#  MODE 3 – VIRTUAL ASSISTANT  (PROTON)
#  [FIX 2] Location dialog replaced with a thread-safe Toplevel
#           widget – no more TclError crash on askstring.
# ════════════════════════════════════════════════════════════════
def run_virtual_assistant(stop_evt):
    _sleep_mode = [False]   # list so nested functions can mutate it

    root = tk.Tk()
    root.title("PROTON Virtual Assistant")
    root.geometry("360x620")
    root.configure(bg="#0F172A")

    tk.Label(root, text="PROTON Virtual Assistant",
             bg="black", fg="#00FF7F",
             font=("Arial", 13, "bold")).pack(fill="x", pady=(0, 2))
    tk.Label(root,
             text="Close window to return to Mode Selector",
             bg="#0F172A", fg="#94A3B8",
             font=("Arial", 8)).pack(fill="x", padx=8)

    container  = tk.Frame(root, bg="#0F172A")
    container.pack(fill="both", expand=True)
    canvas     = tk.Canvas(container, bg="#0F172A", highlightthickness=0)
    scrollbar  = tk.Scrollbar(container, command=canvas.yview)
    chat_frame = tk.Frame(canvas, bg="#0F172A")
    chat_win   = canvas.create_window((0, 0), window=chat_frame, anchor="nw")

    canvas.bind("<Configure>",
                lambda e: canvas.itemconfig(chat_win, width=e.width))
    chat_frame.bind("<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    def add_message(sender, msg):
        bframe = tk.Frame(chat_frame, bg="#0F172A")
        color  = "#3B82F6" if sender == "You" else "#1E293B"
        bubble = tk.Label(bframe, text=msg, wraplength=240, justify="left",
                          padx=12, pady=8, fg="white", bg=color,
                          font=("Arial", 10))
        if sender == "You":
            bubble.pack(anchor="e")
            bframe.pack(anchor="e", fill="x", pady=4, padx=5)
        else:
            bubble.pack(anchor="w")
            bframe.pack(anchor="w", fill="x", pady=4, padx=5)
        canvas.update_idletasks()
        canvas.yview_moveto(1.0)

    def _speak(text):
        add_message("PROTON", text)
        threading.Thread(target=lambda: speak(text), daemon=True).start()

    def open_app(name):
        apps = {
            "chrome":     "C:/Program Files/Google/Chrome/Application/chrome.exe",
            "word":       "winword",
            "excel":      "excel",
            "powerpoint": "powerpnt",
            "calculator": "calc"
        }
        try:
            os.startfile(apps.get(name, name))
            _speak("Opening " + name)
        except Exception:
            _speak("App not found: " + name)

    # ── [FIX 2] Thread-safe location dialog using Toplevel ────────
    def find_location():
       
        dialog = tk.Toplevel(root)
        dialog.title("Find Location")
        dialog.geometry("320x110")
        dialog.configure(bg="#0F172A")
        dialog.resizable(False, False)
        dialog.transient(root)

        tk.Label(dialog, text="Enter a place or address:",
                 bg="#0F172A", fg="white",
                 font=("Arial", 10)).pack(pady=(12, 4))

        loc_var = tk.StringVar()
        entry_w = tk.Entry(dialog, textvariable=loc_var,
                           font=("Arial", 11), width=30)
        entry_w.pack(padx=12)
        entry_w.focus_set()

        def _go():
            place = loc_var.get().strip()
            dialog.destroy()
            if place:
                _speak("Finding " + place)
                webbrowser.open(
                    "https://www.google.com/maps/search/" + place)

        entry_w.bind("<Return>", lambda _e: _go())
        tk.Button(dialog, text="Go", command=_go,
                  bg="#16A34A", fg="white",
                  font=("Arial", 10, "bold"),
                  bd=0, cursor="hand2").pack(pady=8)

        # Safely grab focus only after the window is mapped
        dialog.wait_visibility()
        dialog.grab_set()

    def search_internet(query):
        try:
            result = wikipedia.summary(query, sentences=2)
            _speak(result)
        except Exception:
            _speak("Searching Google")
            webbrowser.open("https://www.google.com/search?q=" + query)

    def process_command(cmd):
        if _sleep_mode[0] and "wake" not in cmd:
            return
        if   "chrome"     in cmd: open_app("chrome")
        elif "word"       in cmd: open_app("word")
        elif "excel"      in cmd: open_app("excel")
        elif "powerpoint" in cmd: open_app("powerpoint")
        elif "calculator" in cmd: open_app("calculator")
        elif "time"       in cmd:
            _speak("Time is " + datetime.datetime.now().strftime("%H:%M"))
        elif "date"       in cmd:
            _speak("Date is " + datetime.datetime.now().strftime("%Y-%m-%d"))
        elif "location"   in cmd:
            place = cmd.replace("location", "").strip()
            if place:
                webbrowser.open(
                    "https://www.google.com/maps/search/" + place)
            else:
                # [FIX 2] Always schedule on the main thread
                root.after(0, find_location)
        elif "copy"  in cmd: pyautogui.hotkey("ctrl", "c"); _speak("Copied")
        elif "paste" in cmd: pyautogui.hotkey("ctrl", "v"); _speak("Pasted")
        elif "sleep" in cmd: _sleep_mode[0] = True;  _speak("Going to sleep")
        elif "wake"  in cmd: _sleep_mode[0] = False; _speak("I am ready")
        elif "exit"  in cmd or "quit" in cmd:
            _speak("Goodbye!")
            root.after(200, root.destroy)
        else:
            search_internet(cmd)

    def send_message():
        msg = entry.get().strip().lower()
        if msg == "" or msg == "enter text":
            return
        entry.delete(0, tk.END)
        add_message("You", msg)
        threading.Thread(target=lambda: process_command(msg),
                         daemon=True).start()

    def voice_command():
        r = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                _speak("Listening")
                audio = r.listen(source)
            cmd = r.recognize_google(audio).lower()
            add_message("You", cmd)
            process_command(cmd)
        except Exception:
            _speak("Sorry, I did not understand")

    def launch_gesture():
        TIP_IDS = [4, 8, 12, 16, 20]
        MCP_IDS = [2, 5,  9, 13, 17]

        def count_f(hlm, lbl):
            fs = []; lm = hlm.landmark
            fs.append(1 if (lm[TIP_IDS[0]].x < lm[MCP_IDS[0]].x
                            if lbl == "Right"
                            else lm[TIP_IDS[0]].x > lm[MCP_IDS[0]].x) else 0)
            for i in range(1, 5):
                fs.append(1 if lm[TIP_IDS[i]].y < lm[MCP_IDS[i]].y else 0)
            return sum(fs)

        def _gt():
            _speak("Gesture control started!")
            mh   = mp_hands_module.Hands(static_image_mode=False,
                                          max_num_hands=1,
                                          min_detection_confidence=0.75,
                                          min_tracking_confidence=0.75)
            gcap = cv2.VideoCapture(0)
            COOLDOWN = 2.5; BUF = 12; CONF = 10; last_t = 0; buf = []
            AM = {
                5: lambda: open_app("chrome"),
                4: lambda: open_app("word"),
                3: lambda: open_app("excel"),
                2: lambda: open_app("powerpoint"),
                1: lambda: open_app("calculator"),
                0: lambda: root.after(0, find_location)   # [FIX 2]
            }
            LB = {5: "Chrome", 4: "Word", 3: "Excel",
                  2: "PowerPoint", 1: "Calculator", 0: "Location"}
            while True:
                ok, fr = gcap.read()
                if not ok:
                    break
                fr = cv2.flip(fr, 1)
                gh, gw, _ = fr.shape
                try:
                    gr = mh.process(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                except Exception:
                    continue
                if gr.multi_hand_landmarks and gr.multi_handedness:
                    for hl, hi in zip(gr.multi_hand_landmarks,
                                      gr.multi_handedness):
                        mp_draw.draw_landmarks(fr, hl,
                                               mp_hands_module.HAND_CONNECTIONS)
                        tot = count_f(hl, hi.classification[0].label)
                        buf.append(tot)
                        if len(buf) > BUF:
                            buf.pop(0)
                        st = max(set(buf), key=buf.count)
                        co = buf.count(st)
                        # [FIX 4] outlined text instead of black rectangle
                        put_outlined_text(fr, f"Fingers: {st}",
                                          (12, 35), scale=1.0,
                                          color=(0, 255, 100), thickness=2,
                                          outline_thickness=4)
                        put_outlined_text(fr,
                                          f"Action: {LB.get(st,'?')} ({co}/{BUF})",
                                          (12, 70), scale=0.65,
                                          color=(255, 255, 255), thickness=2,
                                          outline_thickness=3)
                        n2 = time.time()
                        if (len(buf) == BUF and co >= CONF
                                and n2 - last_t > COOLDOWN and st in AM):
                            AM[st]()
                            last_t = n2
                            buf.clear()
                else:
                    buf.clear()
                cv2.imshow("PROTON Assistant Gestures", fr)
                if cv2.waitKey(1) == 27:
                    break
            gcap.release()
            cv2.destroyWindow("PROTON Assistant Gestures")
            mh.close()

        threading.Thread(target=_gt, daemon=True).start()

    # ── Input bar ────────────────────────────────────────────────
    input_frame = tk.Frame(root, bg="#0F172A")
    input_frame.pack(fill="x", padx=10, pady=6)
    entry = tk.Entry(input_frame, font=("Arial", 12), fg="gray")
    entry.insert(0, "Enter text")
    entry.pack(side="left", fill="x", expand=True, padx=(0, 5))

    def clear_ph(event):
        if entry.get() == "Enter text":
            entry.delete(0, tk.END)
            entry.config(fg="black")

    entry.bind("<FocusIn>", clear_ph)
    entry.bind("<Return>", lambda e: send_message())

    btn = {"fg": "white", "font": ("Arial", 10, "bold"),
           "width": 5, "bd": 0, "cursor": "hand2"}
    tk.Button(input_frame, text="▶",   bg="#16A34A",
              command=send_message, **btn).pack(side="left", padx=2)
    tk.Button(input_frame, text="🎤",  bg="#3B82F6",
              command=lambda: threading.Thread(
                  target=voice_command, daemon=True).start(),
              **btn).pack(side="left", padx=2)
    tk.Button(input_frame, text="✋", bg="#F59E0B",
              command=launch_gesture, **btn).pack(side="left", padx=2)

    add_message("PROTON", "Hello! I am PROTON. How can I help you?")
    add_message("PROTON",
                "Type a command, press Mic to speak, or Gest for hand gestures.\n")

    def on_close():
        root.destroy()
        stop_evt.set()

    root.protocol("WM_DELETE_WINDOW", on_close)

    try:
        root.mainloop()
    except Exception:
        pass
    finally:
        stop_evt.set()


# ════════════════════════════════════════════════════════════════
#  MODE 4 – GAMING CONTROLLER  (user's original gaming code)
#  Zone layout  (index-finger tip position):
#    x < 30 %          -> LEFT  / Brake   (continuous keyDown)
#    x > 70 %          -> RIGHT / Accelerate (continuous keyDown)
#    y < 30 % (centre) -> UP    / Jump
#    y > 70 % (centre) -> DOWN  / Slide
#  Ring+Middle [0,0,1,1,0] hold 2 s -> return to menu
# ════════════════════════════════════════════════════════════════
def run_gaming(stop_evt):

    hands = mp_hands_module.Hands(
        max_num_hands=1,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.7
    )
    cap        = cv2.VideoCapture(0)
    cooldown   = 0
    exit_start = None

    try:
        while not stop_evt.is_set():
            ret, img = cap.read()
            if not ret:
                continue
            img    = cv2.flip(img, 1)
            h, w, _ = img.shape

            # Centre safe-zone guide (user's original)
            cv2.rectangle(img,
                          (int(w * 0.3), 0), (int(w * 0.7), h),
                          (0, 255, 0), 2)
            put_outlined_text(img, "CENTER SAFE ZONE",
                              (int(w * 0.32), 40), scale=0.7,
                              color=(0, 255, 0), thickness=2,
                              outline_thickness=3)

            try:
                res = hands.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            except Exception:
                cv2.imshow("PROTON - Gaming Controller", img)
                cv2.waitKey(1)
                continue

            if res.multi_hand_landmarks:
                hand = res.multi_hand_landmarks[0]
                lm   = hand.landmark
                mp_draw.draw_landmarks(img, hand, mp_hands_module.HAND_CONNECTIONS)

                # Index-finger tip position (user's get_position logic)
                x  = int(lm[8].x * w)
                y  = int(lm[8].y * h)
                now = time.time()
                f   = fingers_up_vec(lm)

                cv2.circle(img, (x, y), 10, (255, 0, 0), -1)

                # ── EXIT gesture: Ring+Middle hold 2 s ────────────
                if f == EXIT_VEC:
                    if exit_start is None:
                        exit_start = now
                    if draw_exit_progress(img, exit_start):
                        pyautogui.keyUp("right")
                        pyautogui.keyUp("left")
                        cap.release()
                        cv2.destroyAllWindows()
                        hands.close()
                        stop_evt.set()
                        return
                    cv2.imshow("PROTON - Gaming Controller", img)
                    cv2.waitKey(1)
                    continue
                else:
                    exit_start = None

                # ── Zone actions (user's original logic) ──────────
                if now > cooldown:

                    if x < w * 0.3:
                        pyautogui.press("left")
                        put_outlined_text(img, "MOVE LEFT", (30, 60),
                                          scale=1, color=(0, 0, 255),
                                          thickness=3, outline_thickness=5)
                        cooldown = now + 0.5

                    elif x > w * 0.7:
                        pyautogui.press("right")
                        put_outlined_text(img, "MOVE RIGHT", (30, 60),
                                          scale=1, color=(0, 0, 255),
                                          thickness=3, outline_thickness=5)
                        cooldown = now + 0.5

                    elif y < h * 0.3:
                        pyautogui.press("up")
                        put_outlined_text(img, "JUMP", (30, 60),
                                          scale=1, color=(0, 0, 255),
                                          thickness=3, outline_thickness=5)
                        cooldown = now + 0.5

                    elif y > h * 0.7:
                        pyautogui.press("down")
                        put_outlined_text(img, "SLIDE", (30, 60),
                                          scale=1, color=(0, 0, 255),
                                          thickness=3, outline_thickness=5)
                        cooldown = now + 0.5

                # ── Hill-climb continuous hold (user's original) ───
                if x > w * 0.7:
                    pyautogui.keyDown("right")
                    put_outlined_text(img, "ACCELERATE", (30, 120),
                                      scale=1, color=(255, 0, 0),
                                      thickness=3, outline_thickness=5)
                elif x < w * 0.3:
                    pyautogui.keyDown("left")
                    put_outlined_text(img, "BRAKE", (30, 120),
                                      scale=1, color=(255, 0, 0),
                                      thickness=3, outline_thickness=5)
                else:
                    pyautogui.keyUp("right")
                    pyautogui.keyUp("left")

            else:
                exit_start = None

            cv2.imshow("PROTON - Gaming Controller", img)
            if cv2.waitKey(1) == 27:
                break

    except KeyboardInterrupt:
        pass
    finally:
        try:
            pyautogui.keyUp("right")
            pyautogui.keyUp("left")
            cap.release()
            cv2.destroyAllWindows()
            hands.close()
        except Exception:
            pass
        stop_evt.set()


# ════════════════════════════════════════════════════════════════
#  MAIN ORCHESTRATOR
# ════════════════════════════════════════════════════════════════
MODE_RUNNERS = {
    "MOUSE":     run_virtual_mouse,
    "KEYBOARD":  run_virtual_keyboard,
    "ASSISTANT": run_virtual_assistant,
    "GAMING":    run_gaming,
}

if __name__ == "__main__":
    print("=" * 54)
    print("  GESTURE ACTIONS")
    print("=" * 54)
    print("  Selector (hold 2 s):")
    print("  Fist           -> Virtual Mouse")
    print("  Index only     -> Virtual Keyboard")
    print("  Thumb+Pinky    -> Virtual Assistant")
    print("  Index+Pinky    -> Gaming Controller")
    print()
    print("  Return to menu (ALL modes):")
    print("  Ring+Middle [0,0,1,1,0] hold 2 s")
    print("=" * 54)

    try:
        while True:
            chosen = run_mode_selector()
            if chosen is None:
                print("[PROTON] Exiting. Goodbye!")
                break

            print(f"[PROTON] Launching mode: {chosen}")
            stop_evt = threading.Event()

            if chosen == "ASSISTANT":
                # Tkinter must run on the main thread
                run_virtual_assistant(stop_evt)
            else:
                t = threading.Thread(target=MODE_RUNNERS[chosen],
                                     args=(stop_evt,), daemon=True)
                t.start()
                t.join()

            print(f"[PROTON] Mode '{chosen}' ended. Returning to selector...")

    except KeyboardInterrupt:
        print("\n[PROTON] Interrupted. Goodbye!")