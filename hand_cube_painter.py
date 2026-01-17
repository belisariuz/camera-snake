import cv2
import datetime
import mediapipe as mp
import numpy as np
import time
import os
import urllib.request
import random
import pygame
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.core.base_options import BaseOptions

# --- Constants & Config ---
WIDTH, HEIGHT = 1280, 720
GRID_SIZE = 40
SNAKE_SIZE = 30
ISO_DEPTH = 15
MODEL_PATH = "hand_landmarker.task"
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
AUDIO_FILE = "eat.wav"
DEATH_AUDIO_FILE = "die.wav"

def ensure_model():
    if not os.path.exists(MODEL_PATH):
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)

def draw_isometric_cube(frame, x, y, size, color, depth=ISO_DEPTH, is_head=False, is_monster=False):
    s = size / 2
    x, y = int(x), int(y)
    
    face_pts = np.array([
        [x - s, y - s], [x + s, y - s],
        [x + s, y + s], [x - s, y + s]
    ], dtype=np.int32)
    
    dx, dy = depth, depth
    back_pts = face_pts + np.array([dx, dy], dtype=np.int32)
    
    c_side_1 = tuple([max(0, c - 40) for c in color])
    c_side_2 = tuple([max(0, c - 80) for c in color])
    
    right_face = np.array([face_pts[1], back_pts[1], back_pts[2], face_pts[2]], dtype=np.int32)
    cv2.fillPoly(frame, [right_face], c_side_1)
    
    bottom_face = np.array([face_pts[2], back_pts[2], back_pts[3], face_pts[3]], dtype=np.int32)
    cv2.fillPoly(frame, [bottom_face], c_side_2)
    
    cv2.fillPoly(frame, [face_pts], color)
    cv2.polylines(frame, [face_pts], True, (255, 255, 255), 2 if is_head or is_monster else 1, cv2.LINE_AA)
    
    if is_monster:
        eye_off = s * 0.4
        cv2.circle(frame, (int(x - eye_off), int(y - eye_off)), 5, (0, 0, 255), -1)
        cv2.circle(frame, (int(x + eye_off), int(y - eye_off)), 5, (0, 0, 255), -1)

    if is_head:
        eye_off = s * 0.4
        cv2.circle(frame, (int(x - eye_off), int(y - eye_off)), 4, (255, 255, 255), -1)
        cv2.circle(frame, (int(x + eye_off), int(y - eye_off)), 4, (255, 255, 255), -1)
        cv2.circle(frame, (int(x - eye_off), int(y - eye_off)), 2, (0, 0, 0), -1)
        cv2.circle(frame, (int(x + eye_off), int(y - eye_off)), 2, (0, 0, 0), -1)

class Blast:
    def __init__(self, x, y, color):
        self.x, self.y = x, y
        self.color = color
        self.start_time = time.time()
        self.particles = []
        for _ in range(25):
            angle = random.uniform(0, 2 * np.pi)
            speed = random.uniform(3, 10)
            self.particles.append({
                'vx': np.cos(angle) * speed,
                'vy': np.sin(angle) * speed,
                'x': x, 'y': y,
                'life': 1.0,
                'size': random.randint(2, 6)
            })

    def draw(self, frame):
        dt = time.time() - self.start_time
        still_alive = False
        for p in self.particles:
            p['x'] += p['vx']
            p['y'] += p['vy']
            p['life'] -= 0.05
            p['vx'] *= 0.95
            p['vy'] *= 0.95
            
            if p['life'] > 0:
                still_alive = True
                alpha = p['life']
                c = tuple([int(cl * alpha) for cl in self.color])
                cv2.circle(frame, (int(p['x']), int(p['y'])), int(p['size']), c, -1)
        return still_alive

class Monster:
    def __init__(self, speed_mult=1.0):
        self.spawn_side = random.choice([-1, 1])
        if self.spawn_side == -1:
            self.pos = np.array([-GRID_SIZE, random.randint(2, HEIGHT//GRID_SIZE - 2) * GRID_SIZE], dtype=float)
            self.vel = np.array([random.uniform(3, 6) * speed_mult, 0])
        else:
            self.pos = np.array([WIDTH + GRID_SIZE, random.randint(2, HEIGHT//GRID_SIZE - 2) * GRID_SIZE], dtype=float)
            self.vel = np.array([-random.uniform(3, 6) * speed_mult, 0])
        self.active = True

    def update(self):
        self.pos += self.vel
        if (self.vel[0] > 0 and self.pos[0] > WIDTH + GRID_SIZE) or \
           (self.vel[0] < 0 and self.pos[0] < -GRID_SIZE):
            self.active = False

class SnakeGame:
    def __init__(self):
        self.reset()
        self.blasts = []
        # Audio Setup
        self.sound_effect = None
        self.death_sound = None
        self.use_music_fallback = False
        try:
            pygame.mixer.init()
            # Eat Sound
            if os.path.exists(AUDIO_FILE):
                try:
                    self.sound_effect = pygame.mixer.Sound(AUDIO_FILE)
                except Exception as e:
                    print(f"Eat Sound Error: {e}")
                    pygame.mixer.music.load(AUDIO_FILE)
                    self.use_music_fallback = True
            
            # Death Sound
            if os.path.exists(DEATH_AUDIO_FILE):
                try:
                    self.death_sound = pygame.mixer.Sound(DEATH_AUDIO_FILE)
                except Exception as e:
                    print(f"Death Sound Error: {e}")

        except Exception as e:
            print(f"Audio Init Error: {e}")

    def reset(self):
        self.snake = [[WIDTH//2, HEIGHT//2]]
        for i in range(1, 5):
            self.snake.append([WIDTH//2 - i*GRID_SIZE, HEIGHT//2])
            
        self.dir = [GRID_SIZE, 0]
        self.next_dir = [GRID_SIZE, 0]
        self.food = self.spawn_item()
        self.bombs = [self.spawn_item() for _ in range(4)]
        self.monsters = []
        
        self.score = 0
        self.alive = True
        self.last_move = time.time()
        self.died_at = 0
        self.max_monsters = 0
        self.move_speed = 0.15

    def spawn_item(self):
        for _ in range(100):
            x = random.randint(2, (WIDTH // GRID_SIZE) - 3) * GRID_SIZE
            y = random.randint(2, (HEIGHT // GRID_SIZE) - 3) * GRID_SIZE
            pos = [x, y]
            
            safe = True
            for part in self.snake:
                if np.linalg.norm(np.array(pos) - np.array(part)) < 20: 
                    safe = False; break
            
            if np.linalg.norm(np.array(pos) - np.array(self.snake[0])) < 100:
                safe = False
                
            if safe: return pos
        return [0, 0]

    def update(self, hand_pos):
        if not self.alive:
            if time.time() - self.died_at > 3: self.reset()
            return

        self.move_speed = max(0.08, 0.15 - (self.score * 0.005))
        self.max_monsters = min(5, int(self.score / 5)) + 1

        if len(self.monsters) < self.max_monsters and random.random() < 0.02:
            self.monsters.append(Monster(1.0 + (self.score * 0.05)))

        for m in self.monsters:
            m.update()
            if np.linalg.norm(m.pos - np.array(self.snake[0])) < GRID_SIZE:
                self.death(); return

        self.monsters = [m for m in self.monsters if m.active]

        if hand_pos is not None:
            hx, hy = hand_pos
            head_x, head_y = self.snake[0]
            dx, dy = hx - head_x, hy - head_y
            threshold = 40
            if abs(dx) > abs(dy):
                if dx > threshold and self.dir[0] == 0: self.next_dir = [GRID_SIZE, 0]
                elif dx < -threshold and self.dir[0] == 0: self.next_dir = [-GRID_SIZE, 0]
            else:
                if dy > threshold and self.dir[1] == 0: self.next_dir = [0, GRID_SIZE]
                elif dy < -threshold and self.dir[1] == 0: self.next_dir = [0, -GRID_SIZE]

        if time.time() - self.last_move > self.move_speed:
            self.dir = self.next_dir
            old_head = self.snake[0]
            new_head = [old_head[0] + self.dir[0], old_head[1] + self.dir[1]]
            
            if new_head[0] < 0 or new_head[0] >= WIDTH or new_head[1] < 0 or new_head[1] >= HEIGHT:
                self.death(); return
            
            for bomb in self.bombs:
                if np.linalg.norm(np.array(new_head) - np.array(bomb)) < 20:
                    self.death(); return

            self.snake.insert(0, new_head)
            
            if np.linalg.norm(np.array(new_head) - np.array(self.food)) < 20:
                self.score += 1
                self.blasts.append(Blast(new_head[0], new_head[1], (0, 255, 0)))
                self.food = self.spawn_item()
                # Audio
                try:
                    if self.sound_effect:
                        self.sound_effect.play()
                    elif self.use_music_fallback:
                        pygame.mixer.music.play()
                except Exception as ex:
                    print(f"Play Error: {ex}")
                
                self.bombs = [self.spawn_item() for _ in range(len(self.bombs))]
                if self.score % 5 == 0: self.bombs.append(self.spawn_item())
            else:
                self.snake.pop()
            
            self.last_move = time.time()

    def death(self):
        self.alive = False
        self.died_at = time.time()
        self.blasts.append(Blast(self.snake[0][0], self.snake[0][1], (0, 0, 255)))
        if self.death_sound:
            try: self.death_sound.play()
            except: pass

    def draw(self, frame):
        self.blasts = [b for b in self.blasts if b.draw(frame)]
        
        f_hue = int((time.time() * 120) % 180)
        f_color = cv2.applyColorMap(np.array([[[f_hue, 200, 255]]], dtype=np.uint8), cv2.COLORMAP_HSV)[0][0]
        draw_isometric_cube(frame, self.food[0], self.food[1], 25, tuple(map(int, f_color)), depth=10)
        
        for bomb in self.bombs:
            draw_isometric_cube(frame, bomb[0], bomb[1], 25, (0, 0, 200), depth=8)

        for m in self.monsters:
            draw_isometric_cube(frame, m.pos[0], m.pos[1], 35, (200, 0, 200), depth=12, is_monster=True)

        for i in range(len(self.snake) - 1, -1, -1):
            part = self.snake[i]
            is_head = (i == 0)
            hue = int((time.time() * 50 + i * 5) % 180)
            color_bgr = cv2.applyColorMap(np.array([[[hue, 255, 255]]], dtype=np.uint8), cv2.COLORMAP_HSV)[0][0]
            draw_isometric_cube(frame, part[0], part[1], SNAKE_SIZE, tuple(map(int, color_bgr)), depth=ISO_DEPTH, is_head=is_head)
            if i > 0:
                prev = self.snake[i-1]
                cv2.line(frame, (int(part[0]), int(part[1])), (int(prev[0]), int(prev[1])), tuple(map(int, color_bgr)), int(SNAKE_SIZE/2))

def main():
    ensure_model()
    detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=vision.RunningMode.VIDEO, num_hands=1,
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5
    ))

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    game = SnakeGame()
    
    win_name = "ISOMETRIC SNAKE X - FULLSCREEN"
    cv2.namedWindow(win_name, cv2.WND_PROP_FULLSCREEN)
    cv2.setWindowProperty(win_name, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    smooth_hand_pos = None
    SMOOTHING_FACTOR = 0.4
    
    # Recording State
    recording = False
    out = None
    os.makedirs("recordings", exist_ok=True)
    rec_start = 0

    while cap.isOpened():
        success, raw = cap.read()
        if not success: break
        
        raw = cv2.flip(raw, 1)
        # Use simple resizing for windowed mode
        display = cv2.resize(raw, (WIDTH, HEIGHT))
        
        overlay = display.copy()
        cv2.rectangle(overlay, (0,0), (WIDTH, HEIGHT), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.8, display, 0.2, 0, display)

        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(raw, cv2.COLOR_BGR2RGB))
        res = detector.detect_for_video(mp_img, int(time.time()*1000))
        
        if res.hand_landmarks:
            # Revert to Index Finger Tip (8)
            lms = res.hand_landmarks[0][8]
            target_x, target_y = lms.x * WIDTH, lms.y * HEIGHT
            
            if smooth_hand_pos is None:
                smooth_hand_pos = np.array([target_x, target_y])
            else:
                smooth_hand_pos = smooth_hand_pos * (1 - SMOOTHING_FACTOR) + np.array([target_x, target_y]) * SMOOTHING_FACTOR
            
            # Pointer Cursor
            cpos = tuple(map(int, smooth_hand_pos))
            cv2.circle(display, cpos, 20, (0, 255, 255), 2, cv2.LINE_AA)
            cv2.circle(display, cpos, 5, (255, 255, 255), -1, cv2.LINE_AA)
            
            # Line to snake head for relative control visual
            if game.alive:
                head = game.snake[0]
                color = (0, 255, 0)
                if np.linalg.norm(smooth_hand_pos - np.array(head)) > 40:
                    color = (0, 165, 255)
                cv2.line(display, (int(head[0]+GRID_SIZE//2), int(head[1]+GRID_SIZE//2)), cpos, color, 2, cv2.LINE_AA)
        else:
            smooth_hand_pos = None

        game.update(smooth_hand_pos)
        game.draw(display)

        cv2.putText(display, f"SCORE: {game.score}", (40, 60), cv2.FONT_HERSHEY_DUPLEX, 1, (255, 255, 255), 2)
        if game.score > 0:
            cv2.putText(display, f"THREAT LEVEL: {game.max_monsters}", (40, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1)

        if not game.alive:
             cv2.putText(display, "CRASHED! REBOOTING...", (WIDTH//2 - 200, HEIGHT//2), cv2.FONT_HERSHEY_DUPLEX, 1.2, (0, 0, 255), 3)

        if recording:
            # Flashing REC dot and border
            if (time.time() - rec_start) % 1.0 < 0.5:
                cv2.circle(display, (WIDTH - 50, 50), 10, (0, 0, 255), -1)
                cv2.putText(display, "REC", (WIDTH - 100, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            cv2.rectangle(display, (0,0), (WIDTH, HEIGHT), (0, 0, 255), 3)
            
            if out: out.write(display)

        cv2.imshow(win_name, display)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'): 
            break
        elif key == ord('r'):
            recording = not recording
            if recording:
                rec_start = time.time()
                ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                filename = os.path.join("recordings", f"snake_game_{ts}.avi")
                fourcc = cv2.VideoWriter_fourcc(*'MJPG')
                out = cv2.VideoWriter(filename, fourcc, 30.0, (WIDTH, HEIGHT))
                print(f"Recording started: {filename}")
            else:
                if out:
                    out.release()
                    out = None
                print("Recording stopped.")

    if out: out.release()

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
