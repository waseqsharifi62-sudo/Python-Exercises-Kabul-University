import json
import math
import random
import sys
import wave
import struct
from pathlib import Path

import pygame

# CAR DODGE - Ultimate Edition
# Procedural graphics and generated sound: no external art/audio files required.

WIDTH, HEIGHT = 960, 640
FPS = 60
TITLE = "CAR DODGE - ULTIMATE EDITION"
LANES = 3
ROAD_W = 450
ROAD_X = (WIDTH - ROAD_W) // 2
LANE_W = ROAD_W // LANES
CAR_W, CAR_H = 58, 104
PLAYER_Y = HEIGHT - CAR_H - 36
SAVE_PATH = Path(__file__).resolve().parent / "data" / "save.json"
DIFFICULTIES = {"Easy": 0.82, "Normal": 1.0, "Hard": 1.22}
WHITE = (245, 248, 250)
GOLD = (255, 211, 70)
ROAD = (48, 51, 56)
ASPHALT_EDGE = (218, 190, 95)
GRASS = (49, 119, 57)
DARK_GRASS = (28, 82, 43)
GLASS = (115, 190, 220)
TRAFFIC_PALETTE = [(42, 116, 220), (232, 184, 54), (226, 226, 224),
                   (135, 75, 190), (65, 160, 112), (210, 75, 60)]

def lane_left(lane):
    return ROAD_X + lane * LANE_W + (LANE_W - CAR_W) // 2

def load_save():
    default = {"high_score": 0, "best_distance": 0, "difficulty": "Normal"}
    try:
        SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        raw = json.loads(SAVE_PATH.read_text(encoding="utf-8")) if SAVE_PATH.exists() else {}
        if isinstance(raw, dict):
            if isinstance(raw.get("high_score"), int) and raw["high_score"] >= 0:
                default["high_score"] = raw["high_score"]
            if isinstance(raw.get("best_distance"), int) and raw["best_distance"] >= 0:
                default["best_distance"] = raw["best_distance"]
            if raw.get("difficulty") in DIFFICULTIES:
                default["difficulty"] = raw["difficulty"]
    except (OSError, ValueError, TypeError):
        pass
    return default

def save_game(data):
    try:
        SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = SAVE_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp.replace(SAVE_PATH)
    except OSError:
        pass

def make_tone(path, frequency=440, duration=0.22, volume=0.35, sweep=0):
    """Create a small WAV tone using only Python's standard library."""
    rate = 22050
    count = int(rate * duration)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        frames = bytearray()
        for i in range(count):
            t = i / rate
            f = frequency + sweep * (i / max(1, count))
            envelope = min(1.0, i / 250) * min(1.0, (count - i) / 900)
            sample = int(32767 * volume * envelope * math.sin(2 * math.pi * f * t))
            frames.extend(struct.pack("<h", sample))
        wav.writeframes(frames)

class Audio:
    def __init__(self):
        self.enabled = True
        self.sounds = {}
        try:
            pygame.mixer.init()
            sound_dir = Path(__file__).resolve().parent / "data" / "audio"
            sound_dir.mkdir(parents=True, exist_ok=True)
            specs = {
                "pickup": (880, .18, .35, 550),
                "nitro": (180, .55, .42, 850),
                "shield": (620, .28, .30, 300),
                "crash": (95, .55, .50, -35),
                "click": (520, .07, .22, 0),
                "engine": (72, .75, .10, 18),
                "engine_fast": (145, .75, .12, 55),
                "gameover": (330, .7, .32, -220),
            }
            for name, spec in specs.items():
                path = sound_dir / f"{name}.wav"
                if not path.exists():
                    make_tone(path, *spec)
                self.sounds[name] = pygame.mixer.Sound(str(path))
            self.engine_channel = pygame.mixer.Channel(0)
            self.engine_channel.play(self.sounds["engine"], loops=-1)
            self.engine_channel.set_volume(.10)
        except (pygame.error, OSError):
            self.enabled = False

    def play(self, name):
        if self.enabled and name in self.sounds:
            try:
                self.sounds[name].play()
            except pygame.error:
                pass

    def engine(self, boost=False, active=True):
        if not self.enabled:
            return
        sound = self.sounds["engine_fast" if boost else "engine"]
        if not active:
            self.engine_channel.set_volume(0)
        else:
            self.engine_channel.set_volume(.13 if boost else .075)
            if not self.engine_channel.get_busy():
                self.engine_channel.play(sound, loops=-1)
            # Restart only when changing the engine sample.
            current = self.engine_channel.get_sound()
            if current != sound:
                self.engine_channel.play(sound, loops=-1)

class Particle:
    def __init__(self, x, y, color, velocity, life, radius):
        self.x, self.y = float(x), float(y)
        self.vx, self.vy = velocity
        self.color = color
        self.life = self.max_life = life
        self.radius = radius

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt

    def draw(self, surface):
        if self.life > 0:
            r = max(1, int(self.radius * self.life / self.max_life))
            pygame.draw.circle(surface, self.color, (int(self.x), int(self.y)), r)

class Car:
    def __init__(self, lane, color, style="sport"):
        self.lane = lane
        self.x = float(lane_left(lane))
        self.y = float(-CAR_H - random.randint(0, 80))
        self.rect = pygame.Rect(round(self.x), round(self.y), CAR_W, CAR_H)
        self.color = color
        self.style = style
        self.speed = random.uniform(230, 310)
        self.passed = False

    def update(self, dt, multiplier=1):
        self.y += self.speed * multiplier * dt
        self.rect.y = round(self.y)

def draw_car(surface, rect, color, style="sport", flame=False, shield=False):
    # Wheels
    wheel = (18, 19, 22)
    for y in (rect.y + 20, rect.bottom - 34):
        pygame.draw.rect(surface, wheel, (rect.x - 4, y, 8, 22), border_radius=3)
        pygame.draw.rect(surface, wheel, (rect.right - 4, y, 8, 22), border_radius=3)
    # Body silhouette
    body = rect.inflate(-7, 0)
    pygame.draw.rect(surface, color, body, border_radius=13)
    pygame.draw.rect(surface, tuple(max(0, c - 38) for c in color), body, 2, border_radius=13)
    # Front and rear glass
    pygame.draw.polygon(surface, GLASS, [
        (rect.x + 13, rect.y + 23), (rect.right - 13, rect.y + 23),
        (rect.right - 17, rect.y + 43), (rect.x + 17, rect.y + 43)])
    pygame.draw.polygon(surface, (75, 125, 155), [
        (rect.x + 17, rect.y + 63), (rect.right - 17, rect.y + 63),
        (rect.right - 13, rect.y + 81), (rect.x + 13, rect.y + 81)])
    pygame.draw.line(surface, (225, 235, 240), (rect.centerx, rect.y + 24),
                     (rect.centerx, rect.y + 80), 2)
    pygame.draw.rect(surface, (255, 246, 190), (rect.x + 8, rect.y + 5, 10, 5), border_radius=2)
    pygame.draw.rect(surface, (255, 246, 190), (rect.right - 18, rect.y + 5, 10, 5), border_radius=2)
    pygame.draw.rect(surface, (250, 50, 45), (rect.x + 8, rect.bottom - 8, 10, 4))
    pygame.draw.rect(surface, (250, 50, 45), (rect.right - 18, rect.bottom - 8, 10, 4))
    if style == "rally":
        pygame.draw.rect(surface, (235, 235, 235), (rect.x + 8, rect.y + 48, rect.w - 16, 5))
    elif style == "luxury":
        pygame.draw.line(surface, (235, 210, 100), (rect.x + 8, rect.y + 53),
                         (rect.right - 8, rect.y + 53), 3)
    if flame:
        for side in (rect.centerx - 10, rect.centerx + 10):
            points = [(side - 4, rect.bottom - 1), (side + 4, rect.bottom - 1),
                      (side, rect.bottom + random.randint(13, 27))]
            pygame.draw.polygon(surface, (255, 110, 20), points)
            pygame.draw.polygon(surface, (255, 225, 70),
                                [(side - 2, rect.bottom), (side + 2, rect.bottom),
                                 (side, rect.bottom + 12)])
    if shield:
        pygame.draw.ellipse(surface, (90, 220, 255), rect.inflate(22, 18), 3)

class Pickup:
    TYPES = ("nitro", "shield", "coin")
    COLORS = {"nitro": (30, 190, 255), "shield": (80, 235, 150), "coin": (255, 205, 45)}
    LABELS = {"nitro": "N", "shield": "S", "coin": "$"}

    def __init__(self):
        self.kind = random.choices(self.TYPES, weights=(5, 2, 3))[0]
        self.lane = random.randrange(LANES)
        self.rect = pygame.Rect(lane_left(self.lane) + 13, -42, 32, 38)
        self.phase = random.random() * 6

    def update(self, dt, speed):
        self.rect.y += int(speed * dt)
        self.phase += dt * 5

    def draw(self, surface, font):
        color = self.COLORS[self.kind]
        glow = self.rect.inflate(12, 12)
        pygame.draw.ellipse(surface, tuple(c // 3 for c in color), glow)
        pygame.draw.rect(surface, color, self.rect, border_radius=9)
        label = font.render(self.LABELS[self.kind], True, (15, 25, 35))
        surface.blit(label, label.get_rect(center=self.rect.center))

class Game:
    def __init__(self, data, audio):
        self.data, self.audio = data, audio
        self.font = pygame.font.SysFont("arial", 22, bold=True)
        self.small = pygame.font.SysFont("arial", 16)
        self.big = pygame.font.SysFont("arial", 58, bold=True)
        self.reset()

    def reset(self):
        self.player_lane = 1
        self.player_x = float(lane_left(1))
        self.player_rect = pygame.Rect(round(self.player_x), PLAYER_Y, CAR_W, CAR_H)
        self.traffic, self.pickups, self.particles = [], [], []
        self.elapsed = self.distance = 0.0
        self.score = self.passed = 0
        self.level = 1
        self.spawn_timer = 0
        self.pickup_timer = 5
        self.road_offset = 0
        self.nitro_time = self.shield_time = 0
        self.weather = random.choice(("clear", "rain", "fog"))
        self.weather_timer = 22
        self.night = False
        self.day_timer = 30
        self.state = "playing"
        self.new_record = False
        self.shake = 0
        self.last_boost = False

    @property
    def boost(self):
        return self.nitro_time > 0

    def move(self, direction):
        self.player_lane = max(0, min(LANES - 1, self.player_lane + direction))

    def key(self, key):
        if key in (pygame.K_LEFT, pygame.K_a):
            self.move(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.move(1)
        elif key == pygame.K_SPACE:
            self.state = "paused" if self.state == "playing" else "playing"
        elif key == pygame.K_ESCAPE:
            self.state = "menu"

    def spawn_traffic(self):
        occupied = {c.lane for c in self.traffic if c.rect.bottom < 180}
        choices = [i for i in range(LANES) if i not in occupied]
        if choices:
            lane = random.choice(choices)
            style = random.choice(("sport", "luxury", "rally"))
            self.traffic.append(Car(lane, random.choice(TRAFFIC_PALETTE), style))

    def spawn_pickup(self):
        occupied = {c.lane for c in self.traffic if c.rect.top < 210}
        choices = [i for i in range(LANES) if i not in occupied]
        if choices:
            p = Pickup()
            if p.lane in occupied:
                p.lane = random.choice(choices)
                p.rect.x = lane_left(p.lane) + 13
            self.pickups.append(p)

    def collect(self, pickup):
        if pickup.kind == "nitro":
            self.nitro_time = 5.0
            self.audio.play("nitro")
        elif pickup.kind == "shield":
            self.shield_time = 7.0
            self.audio.play("shield")
        else:
            self.score += 250
            self.audio.play("pickup")
        for _ in range(18):
            self.particles.append(Particle(pickup.rect.centerx, pickup.rect.centery,
                Pickup.COLORS[pickup.kind], (random.uniform(-100, 100), random.uniform(-150, 50)),
                random.uniform(.3, .7), random.randint(2, 5)))

    def crash(self):
        if self.shield_time > 0:
            self.shield_time = 0
            self.audio.play("shield")
            self.shake = .25
            for _ in range(24):
                self.particles.append(Particle(self.player_rect.centerx, self.player_rect.centery,
                    (90, 220, 255), (random.uniform(-220, 220), random.uniform(-220, 220)), .6, 4))
            return
        self.state = "gameover"
        self.audio.play("crash")
        self.audio.play("gameover")
        self.shake = .45
        if self.score > self.data["high_score"]:
            self.data["high_score"] = self.score
            self.new_record = True
        self.data["best_distance"] = max(self.data["best_distance"], int(self.distance))
        save_game(self.data)

    def update(self, dt):
        if self.state != "playing":
            self.audio.engine(active=False)
            return
        self.elapsed += dt
        self.level = min(8, 1 + int(self.elapsed // 18))
        self.nitro_time = max(0, self.nitro_time - dt)
        self.shield_time = max(0, self.shield_time - dt)
        self.shake = max(0, self.shake - dt)
        self.day_timer -= dt
        if self.day_timer <= 0:
            self.night = not self.night
            self.day_timer = 30
        self.weather_timer -= dt
        if self.weather_timer <= 0:
            self.weather = random.choice(("clear", "rain", "fog"))
            self.weather_timer = random.uniform(18, 28)

        diff = DIFFICULTIES[self.data["difficulty"]]
        world_speed = (245 + self.level * 26) * diff * (4 if self.boost else 1)
        self.road_offset = (self.road_offset + world_speed * dt) % 90
        self.distance += world_speed * dt / 18
        self.player_x += (lane_left(self.player_lane) - self.player_x) * min(1, 14 * dt)
        self.player_rect.x = round(self.player_x)

        self.spawn_timer += dt
        if self.spawn_timer >= max(.42, 1.15 - self.level * .075):
            self.spawn_timer = 0
            self.spawn_traffic()
        self.pickup_timer -= dt
        if self.pickup_timer <= 0:
            self.spawn_pickup()
            self.pickup_timer = random.uniform(8, 12)

        traffic_multiplier = 1.0 + (0.20 if self.boost else 0)
        for car in self.traffic:
            car.update(dt, traffic_multiplier)
            if not car.passed and car.rect.top > self.player_rect.bottom:
                car.passed = True
                self.passed += 1
        self.traffic = [c for c in self.traffic if c.rect.top < HEIGHT + 30]

        for item in self.pickups:
            item.update(dt, world_speed * .82)
            if self.player_rect.inflate(-10, -12).colliderect(item.rect):
                self.collect(item)
                item.rect.y = HEIGHT + 100
        self.pickups = [p for p in self.pickups if p.rect.top < HEIGHT]

        hitbox = self.player_rect.inflate(-16, -20)
        for car in self.traffic:
            if hitbox.colliderect(car.rect.inflate(-15, -18)):
                self.crash()
                break

        for particle in self.particles:
            particle.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]
        self.score = max(self.score, int(self.elapsed * 12) + self.passed * 45)
        self.audio.engine(self.boost, active=True)

        if self.boost:
            for _ in range(3):
                self.particles.append(Particle(self.player_rect.centerx + random.randint(-12, 12),
                    self.player_rect.bottom, random.choice(((255, 100, 20), (255, 210, 55), (80, 180, 255))),
                    (random.uniform(-25, 25), random.uniform(100, 220)), .28, random.randint(3, 7)))

    def draw_background(self, surface):
        surface.fill(DARK_GRASS if self.night else GRASS)
        # Layered hills and roadside vegetation.
        for side in (0, 1):
            xbase = 0 if side == 0 else ROAD_X + ROAD_W
            for i in range(8):
                y = (i * 105 + int(self.road_offset * .55)) % (HEIGHT + 100) - 70
                x = xbase + (24 + (i * 37) % 100) if side == 0 else xbase + 24 + (i * 37) % 100
                color = (27, 72, 39) if self.night else (35 + i % 3 * 8, 100 + i % 3 * 9, 45)
                pygame.draw.circle(surface, color, (x, y), 28 + (i % 3) * 7)
                pygame.draw.circle(surface, (38, 115, 52) if not self.night else (35, 85, 48),
                                   (x - 8, y - 8), 17)
                # Occasional rocks / flowers
                if i % 3 == 0:
                    pygame.draw.ellipse(surface, (100, 105, 95), (x + 24, y + 20, 18, 10))
                if i % 4 == 0:
                    pygame.draw.circle(surface, (245, 210, 110), (x - 20, y + 25), 3)
        pygame.draw.rect(surface, ROAD, (ROAD_X, 0, ROAD_W, HEIGHT))
        pygame.draw.rect(surface, ASPHALT_EDGE, (ROAD_X - 5, 0, 5, HEIGHT))
        pygame.draw.rect(surface, ASPHALT_EDGE, (ROAD_X + ROAD_W, 0, 5, HEIGHT))
        for i in (1, 2):
            x = ROAD_X + i * LANE_W
            y = self.road_offset - 90
            while y < HEIGHT:
                pygame.draw.rect(surface, (235, 235, 225), (x - 3, y, 6, 48), border_radius=2)
                y += 90
        # roadside wooden posts
        for side in (0, 1):
            x = ROAD_X - 22 if side == 0 else ROAD_X + ROAD_W + 15
            for i in range(7):
                y = (i * 110 + int(self.road_offset)) % (HEIGHT + 110) - 60
                pygame.draw.rect(surface, (210, 205, 175), (x, y, 7, 24), border_radius=2)

    def draw(self, surface):
        self.draw_background(surface)
        for p in self.pickups:
            p.draw(surface, self.small)
        for car in self.traffic:
            draw_car(surface, car.rect, car.color, car.style)
        draw_car(surface, self.player_rect, (205, 38, 42), "rally",
                 flame=self.boost, shield=self.shield_time > 0)
        for particle in self.particles:
            particle.draw(surface)

        # Weather overlays
        if self.weather == "rain":
            for i in range(55):
                x = (i * 83 + int(self.elapsed * 270)) % WIDTH
                y = (i * 47 + int(self.elapsed * 480)) % HEIGHT
                pygame.draw.line(surface, (145, 185, 210), (x, y), (x - 5, y + 13), 1)
        elif self.weather == "fog":
            fog = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            fog.fill((205, 215, 220, 48))
            surface.blit(fog, (0, 0))

        if self.night:
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((8, 14, 45, 105))
            surface.blit(shade, (0, 0))
            # Headlight cone
            pygame.draw.polygon(surface, (255, 245, 175, 35), [
                (self.player_rect.x + 8, self.player_rect.y),
                (self.player_rect.right - 8, self.player_rect.y),
                (self.player_rect.right + 95, 0), (self.player_rect.x - 95, 0)])

        panel = pygame.Surface((240, 160), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 145))
        surface.blit(panel, (12, 12))
        labels = [
            f"SCORE  {self.score}", f"BEST   {self.data['high_score']}",
            f"DIST   {int(self.distance)} m", f"LEVEL  {self.level}/8",
            f"WEATHER {self.weather.upper()}",
        ]
        for i, line in enumerate(labels):
            surface.blit(self.font.render(line, True, WHITE), (25, 23 + i * 28))
        # Power status
        status = []
        if self.boost: status.append(f"NITRO {self.nitro_time:.1f}s")
        if self.shield_time > 0: status.append(f"SHIELD {self.shield_time:.1f}s")
        if status:
            surface.blit(self.font.render("  |  ".join(status), True, GOLD), (275, 22))
        hint = self.small.render("LEFT / RIGHT or A / D: steer     SPACE: pause     ESC: menu", True, WHITE)
        surface.blit(hint, (15, HEIGHT - 25))

        if self.night:
            pass
        if self.state in ("paused", "gameover"):
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 175))
            surface.blit(overlay, (0, 0))
            title = "PAUSED" if self.state == "paused" else "GAME OVER"
            t = self.big.render(title, True, WHITE)
            surface.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 65)))
            lines = [f"Score: {self.score}", f"Best: {self.data['high_score']}"]
            if self.new_record: lines.append("NEW RECORD!")
            for i, line in enumerate(lines):
                txt = self.font.render(line, True, GOLD if line == "NEW RECORD!" else WHITE)
                surface.blit(txt, txt.get_rect(center=(WIDTH // 2, HEIGHT // 2 + i * 34)))
            hint = self.small.render("SPACE: resume" if self.state == "paused" else "R: retry    ENTER: menu", True, WHITE)
            surface.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 115)))

class Menu:
    def __init__(self, data):
        self.data = data
        self.title = pygame.font.SysFont("arial", 66, bold=True)
        self.font = pygame.font.SysFont("arial", 28, bold=True)
        self.small = pygame.font.SysFont("arial", 18)
        self.selected = 0
        self.items = ["PLAY", "DIFFICULTY: " + data["difficulty"], "QUIT"]

    def draw(self, surface):
        surface.fill((30, 92, 48))
        # Decorative mountain layers
        pygame.draw.polygon(surface, (48, 112, 70), [(0, 300), (180, 80), (360, 300)])
        pygame.draw.polygon(surface, (38, 88, 60), [(250, 310), (540, 55), (800, 310)])
        pygame.draw.polygon(surface, (58, 125, 75), [(650, 300), (850, 95), (WIDTH, 300)])
        pygame.draw.rect(surface, ROAD, (ROAD_X, 0, ROAD_W, HEIGHT))
        for i in (1, 2):
            x = ROAD_X + i * LANE_W
            for y in range(-20, HEIGHT, 90):
                pygame.draw.rect(surface, WHITE, (x - 3, y, 6, 45))
        title = self.title.render("CAR DODGE", True, GOLD)
        surface.blit(title, title.get_rect(center=(WIDTH // 2, 145)))
        sub = self.small.render("ULTIMATE EDITION  |  NATURE RACING", True, WHITE)
        surface.blit(sub, sub.get_rect(center=(WIDTH // 2, 198)))
        self.items[1] = "DIFFICULTY: " + self.data["difficulty"]
        for i, item in enumerate(self.items):
            rect = pygame.Rect(0, 0, 330, 58)
            rect.center = (WIDTH // 2, 310 + i * 78)
            color = (185, 48, 45) if i == self.selected else (35, 45, 55)
            pygame.draw.rect(surface, color, rect, border_radius=12)
            pygame.draw.rect(surface, WHITE, rect, 2, border_radius=12)
            txt = self.font.render(item, True, WHITE)
            surface.blit(txt, txt.get_rect(center=rect.center))
        best = self.small.render(f"BEST SCORE: {self.data['high_score']}", True, WHITE)
        surface.blit(best, best.get_rect(center=(WIDTH // 2, 570)))
        hint = self.small.render("ARROWS / W S: select     ENTER: confirm", True, (220, 225, 225))
        surface.blit(hint, hint.get_rect(center=(WIDTH // 2, 612)))

def main():
    pygame.init()
    pygame.display.set_caption(TITLE)
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
    canvas = pygame.Surface((WIDTH, HEIGHT))
    clock = pygame.time.Clock()
    data = load_save()
    audio = Audio()
    menu = Menu(data)
    game = None
    mode = "menu"
    running = True

    while running:
        dt = min(clock.tick(FPS) / 1000, .05)
        win_w, win_h = screen.get_size()
        scale = min(win_w / WIDTH, win_h / HEIGHT)
        draw_w, draw_h = int(WIDTH * scale), int(HEIGHT * scale)
        off_x, off_y = (win_w - draw_w) // 2, (win_h - draw_h) // 2

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
            elif event.type == pygame.KEYDOWN:
                if mode == "menu":
                    if event.key in (pygame.K_UP, pygame.K_w):
                        menu.selected = (menu.selected - 1) % 3
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        menu.selected = (menu.selected + 1) % 3
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        if menu.selected == 0:
                            game = Game(data, audio)
                            mode = "game"
                        elif menu.selected == 1:
                            names = list(DIFFICULTIES)
                            idx = names.index(data["difficulty"])
                            data["difficulty"] = names[(idx + 1) % len(names)]
                            save_game(data)
                        else:
                            running = False
                elif mode == "game":
                    if game.state == "gameover":
                        if event.key == pygame.K_r:
                            game.reset()
                        elif event.key in (pygame.K_RETURN, pygame.K_ESCAPE):
                            mode = "menu"
                    elif event.key == pygame.K_ESCAPE:
                        mode = "menu"
                    else:
                        game.key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Touch taps are delivered as mouse clicks by many Pygame Android builds.
                x = int((event.pos[0] - off_x) / max(scale, .01))
                y = int((event.pos[1] - off_y) / max(scale, .01))
                if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                    if mode == "menu":
                        if 280 <= y <= 368:
                            game = Game(data, audio)
                            mode = "game"
                        elif 368 < y <= 445:
                            names = list(DIFFICULTIES)
                            idx = names.index(data["difficulty"])
                            data["difficulty"] = names[(idx + 1) % len(names)]
                            save_game(data)
                        elif 445 < y <= 525:
                            running = False
                    elif mode == "game":
                        if game.state == "gameover":
                            game.reset()
                        elif game.state == "paused":
                            game.state = "playing"
                        elif y > HEIGHT * .72:
                            game.move(1 if x > WIDTH // 2 else -1)
                        else:
                            game.move(1 if x > WIDTH // 2 else -1)

        if mode == "menu":
            menu.draw(canvas)
            audio.engine(active=False)
        else:
            if game.state == "gameover" and pygame.key.get_pressed()[pygame.K_RETURN]:
                mode = "menu"
            game.update(dt)
            game.draw(canvas)

        screen.fill((0, 0, 0))
        scaled = pygame.transform.smoothscale(canvas, (draw_w, draw_h))
        screen.blit(scaled, (off_x, off_y))
        pygame.display.flip()

    save_game(data)
    audio.engine(active=False)
    pygame.quit()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        pygame.quit()
        print("Game error:", exc)
        raise
