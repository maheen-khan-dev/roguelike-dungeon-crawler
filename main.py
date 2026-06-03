import curses
import random
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict
from enum import Enum, auto

# ─── Enums & Constants ────────────────────────────────────────────────────────

class TileType(Enum):
    WALL       = auto()
    FLOOR      = auto()
    CORRIDOR   = auto()
    DOOR       = auto()
    STAIRS_DOWN= auto()
    STAIRS_UP  = auto()

class ItemType(Enum):
    WEAPON   = auto()
    ARMOR    = auto()
    POTION   = auto()
    SCROLL   = auto()
    GOLD     = auto()

class EnemyType(Enum):
    RAT      = auto()
    GOBLIN   = auto()
    ORC      = auto()
    TROLL    = auto()
    SKELETON = auto()
    DRAGON   = auto()

MAP_W, MAP_H = 80, 40
FOV_RADIUS    = 8
MAX_ROOMS     = 15
MIN_ROOM_SIZE = 4
MAX_ROOM_SIZE = 12

# ─── Data Classes ─────────────────────────────────────────────────────────────

@dataclass
class Point:
    x: int
    y: int
    def __eq__(self, o): return self.x == o.x and self.y == o.y
    def __hash__(self):  return hash((self.x, self.y))

@dataclass
class Rect:
    x: int; y: int; w: int; h: int
    def center(self): return Point(self.x + self.w // 2, self.y + self.h // 2)
    def overlaps(self, o, pad=1):
        return (self.x - pad < o.x + o.w and self.x + self.w + pad > o.x and
                self.y - pad < o.y + o.h and self.y + self.h + pad > o.y)
    def inner_points(self):
        return [Point(x, y)
                for x in range(self.x + 1, self.x + self.w - 1)
                for y in range(self.y + 1, self.y + self.h - 1)]

@dataclass
class Item:
    name:       str
    item_type:  ItemType
    symbol:     str
    pos:        Point
    value:      int = 0
    attack:     int = 0
    defense:    int = 0
    heal:       int = 0
    identified: bool = True

@dataclass
class Entity:
    name:       str
    enemy_type: EnemyType
    symbol:     str
    pos:        Point
    hp:         int
    max_hp:     int
    attack:     int
    defense:    int
    xp_reward:  int
    color_pair: int = 1
    alive:      bool = True
    description:str = ""

@dataclass
class Player:
    pos:      Point     = field(default_factory=lambda: Point(0, 0))
    hp:       int       = 30
    max_hp:   int       = 30
    attack:   int       = 5
    defense:  int       = 2
    xp:       int       = 0
    xp_next:  int       = 50
    level:    int       = 1
    gold:     int       = 0
    floor:    int       = 1
    inventory:List[Item]= field(default_factory=list)
    equipped_weapon: Optional[Item] = None
    equipped_armor:  Optional[Item] = None
    messages: List[str] = field(default_factory=list)

    def total_attack(self):
        return self.attack + (self.equipped_weapon.attack if self.equipped_weapon else 0)
    def total_defense(self):
        return self.defense + (self.equipped_armor.defense if self.equipped_armor else 0)
    def add_message(self, msg):
        self.messages.append(msg)
        if len(self.messages) > 6:
            self.messages.pop(0)
    def gain_xp(self, amount):
        self.xp += amount
        if self.xp >= self.xp_next:
            self.level_up()
    def level_up(self):
        self.xp -= self.xp_next
        self.xp_next = int(self.xp_next * 1.6)
        self.level   += 1
        self.max_hp  += 8
        self.hp       = min(self.hp + 8, self.max_hp)
        self.attack  += 2
        self.defense += 1
        self.add_message(f"Level up! You are now level {self.level}!")

# ─── Map Generation ───────────────────────────────────────────────────────────

class Dungeon:
    def __init__(self, floor: int):
        self.floor   = floor
        self.tiles   = [[TileType.WALL] * MAP_H for _ in range(MAP_W)]
        self.visible = [[False] * MAP_H for _ in range(MAP_W)]
        self.explored= [[False] * MAP_H for _ in range(MAP_W)]
        self.rooms: List[Rect] = []
        self.entities: List[Entity] = []
        self.items:    List[Item]   = []
        self.stairs_down: Optional[Point] = None
        self.stairs_up:   Optional[Point] = None
        self._generate()

    def _generate(self):
        rooms = []
        attempts = 0
        while len(rooms) < MAX_ROOMS and attempts < 200:
            attempts += 1
            w = random.randint(MIN_ROOM_SIZE, MAX_ROOM_SIZE)
            h = random.randint(MIN_ROOM_SIZE, MAX_ROOM_SIZE)
            x = random.randint(1, MAP_W - w - 1)
            y = random.randint(1, MAP_H - h - 1)
            r = Rect(x, y, w, h)
            if not any(r.overlaps(e) for e in rooms):
                self._carve_room(r)
                if rooms:
                    self._carve_corridor(rooms[-1].center(), r.center())
                rooms.append(r)
        self.rooms = rooms

        first_center = rooms[0].center()
        last_center  = rooms[-1].center()
        self.stairs_up   = Point(first_center.x, first_center.y)
        self.stairs_down = Point(last_center.x,  last_center.y)
        self.tiles[self.stairs_up.x][self.stairs_up.y]     = TileType.STAIRS_UP
        self.tiles[self.stairs_down.x][self.stairs_down.y] = TileType.STAIRS_DOWN

        for i, room in enumerate(rooms):
            if i == 0: continue
            self._place_enemies(room)
            self._place_items(room)

    def _carve_room(self, r: Rect):
        for x in range(r.x, r.x + r.w):
            for y in range(r.y, r.y + r.h):
                if 0 <= x < MAP_W and 0 <= y < MAP_H:
                    self.tiles[x][y] = TileType.FLOOR

    def _carve_corridor(self, a: Point, b: Point):
        x, y = a.x, a.y
        if random.random() < 0.5:
            while x != b.x:
                x += 1 if b.x > x else -1
                self.tiles[x][y] = TileType.CORRIDOR
            while y != b.y:
                y += 1 if b.y > y else -1
                self.tiles[x][y] = TileType.CORRIDOR
        else:
            while y != b.y:
                y += 1 if b.y > y else -1
                self.tiles[x][y] = TileType.CORRIDOR
            while x != b.x:
                x += 1 if b.x > x else -1
                self.tiles[x][y] = TileType.CORRIDOR

    def _place_enemies(self, room: Rect):
        count = random.randint(0, 2 + self.floor // 2)
        pts   = room.inner_points()
        for _ in range(count):
            if not pts: break
            pt = random.choice(pts)
            pts.remove(pt)
            self.entities.append(self._make_enemy(pt))

    def _make_enemy(self, pos: Point) -> Entity:
        floor = self.floor
        pool  = [EnemyType.RAT, EnemyType.GOBLIN]
        if floor >= 2: pool += [EnemyType.SKELETON]
        if floor >= 3: pool += [EnemyType.ORC]
        if floor >= 5: pool += [EnemyType.TROLL]
        if floor >= 7: pool += [EnemyType.DRAGON]
        et = random.choice(pool)
        scale = 1 + (floor - 1) * 0.15
        templates = {
            EnemyType.RAT:      ("Rat",      "r", 6,  1, 1, 2,  1,  "A dirty sewer rat."),
            EnemyType.GOBLIN:   ("Goblin",   "g", 10, 3, 3, 1,  5,  "A green sneaky goblin."),
            EnemyType.SKELETON: ("Skeleton", "s", 15, 4, 2, 3,  8,  "An undead skeleton."),
            EnemyType.ORC:      ("Orc",      "o", 22, 6, 4, 2,  15, "A brutish orc warrior."),
            EnemyType.TROLL:    ("Troll",    "T", 40, 9, 6, 1,  30, "A regenerating troll."),
            EnemyType.DRAGON:   ("Dragon",   "D", 60,14, 8, 2,  80, "An ancient wyrm!"),
        }
        n, sym, hp, atk, dfn, spd, xp, desc = templates[et]
        hp  = int(hp  * scale)
        atk = int(atk * scale)
        dfn = int(dfn * scale)
        xp  = int(xp  * scale)
        color = {
            EnemyType.RAT:4, EnemyType.GOBLIN:3, EnemyType.SKELETON:7,
            EnemyType.ORC:2, EnemyType.TROLL:5,  EnemyType.DRAGON:6,
        }[et]
        return Entity(n, et, sym, pos, hp, hp, atk, dfn, xp, color, description=desc)

    def _place_items(self, room: Rect):
        if random.random() < 0.6:
            pts = room.inner_points()
            if pts:
                pt = random.choice(pts)
                self.items.append(self._make_item(pt))

    def _make_item(self, pos: Point) -> Item:
        roll = random.random()
        floor = self.floor
        if roll < 0.25:
            weapons = [
                Item("Dagger",      ItemType.WEAPON, "/", pos, 10, attack=2),
                Item("Short Sword", ItemType.WEAPON, "/", pos, 25, attack=4),
                Item("Broadsword",  ItemType.WEAPON, "/", pos, 60, attack=7),
                Item("Battle Axe",  ItemType.WEAPON, "/", pos, 80, attack=10),
            ]
            return random.choice(weapons[:min(floor+1, 4)])
        elif roll < 0.45:
            armors = [
                Item("Leather Armor", ItemType.ARMOR, "[", pos, 20, defense=2),
                Item("Chain Mail",    ItemType.ARMOR, "[", pos, 50, defense=4),
                Item("Plate Armor",   ItemType.ARMOR, "[", pos, 100,defense=7),
            ]
            return random.choice(armors[:min(floor, 3)])
        elif roll < 0.70:
            potions = [
                Item("Health Potion",  ItemType.POTION, "!", pos, 15, heal=15),
                Item("Greater Potion", ItemType.POTION, "!", pos, 30, heal=30),
            ]
            return random.choice(potions)
        elif roll < 0.85:
            return Item("Magic Scroll", ItemType.SCROLL, "?", pos, 20)
        else:
            g = random.randint(5, 30 + floor * 5)
            return Item(f"{g} Gold", ItemType.GOLD, "$", pos, g)

    def is_walkable(self, x, y) -> bool:
        if not (0 <= x < MAP_W and 0 <= y < MAP_H): return False
        return self.tiles[x][y] != TileType.WALL

    def compute_fov(self, ox, oy, radius):
        self.visible = [[False] * MAP_H for _ in range(MAP_W)]
        self.visible[ox][oy] = True
        self.explored[ox][oy] = True
        for angle in range(360):
            rad = math.radians(angle)
            rx, ry = float(ox), float(oy)
            dx, dy = math.cos(rad), math.sin(rad)
            for _ in range(radius):
                rx += dx; ry += dy
                ix, iy = int(rx), int(ry)
                if not (0 <= ix < MAP_W and 0 <= iy < MAP_H): break
                self.visible[ix][iy]  = True
                self.explored[ix][iy] = True
                if self.tiles[ix][iy] == TileType.WALL: break

    def entity_at(self, x, y) -> Optional[Entity]:
        for e in self.entities:
            if e.alive and e.pos.x == x and e.pos.y == y:
                return e
        return None

    def item_at(self, x, y) -> Optional[Item]:
        for it in self.items:
            if it.pos.x == x and it.pos.y == y:
                return it
        return None

# ─── AI ────────────────────────────────────────────────────────────────────────

def enemy_ai(entity: Entity, dungeon: Dungeon, player: Player):
    if not entity.alive: return
    px, py = player.pos.x, player.pos.y
    ex, ey = entity.pos.x, entity.pos.y
    dist   = abs(px - ex) + abs(py - ey)
    if not dungeon.visible[ex][ey]: return
    if dist == 1:
        dmg = max(0, entity.attack - player.total_defense() + random.randint(-1, 2))
        player.hp -= dmg
        if dmg > 0:
            player.add_message(f"{entity.name} hits you for {dmg} damage!")
        else:
            player.add_message(f"{entity.name} misses you!")
        return
    dx = 0 if px == ex else (1 if px > ex else -1)
    dy = 0 if py == ey else (1 if py > ey else -1)
    moves = [(dx, dy), (dx, 0), (0, dy), (-dx, 0), (0, -dy)]
    for mx, my in moves:
        nx, ny = ex + mx, ey + my
        if dungeon.is_walkable(nx, ny) and not dungeon.entity_at(nx, ny):
            entity.pos = Point(nx, ny)
            break

# ─── Rendering ────────────────────────────────────────────────────────────────

TILE_CHARS = {
    TileType.WALL:        ('#', 0),
    TileType.FLOOR:       ('.', 0),
    TileType.CORRIDOR:    ('.', 0),
    TileType.DOOR:        ('+', 3),
    TileType.STAIRS_DOWN: ('>', 3),
    TileType.STAIRS_UP:   ('<', 3),
}

def init_colors():
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1,  curses.COLOR_WHITE,   -1)
    curses.init_pair(2,  curses.COLOR_GREEN,   -1)
    curses.init_pair(3,  curses.COLOR_YELLOW,  -1)
    curses.init_pair(4,  curses.COLOR_RED,     -1)
    curses.init_pair(5,  curses.COLOR_CYAN,    -1)
    curses.init_pair(6,  curses.COLOR_MAGENTA, -1)
    curses.init_pair(7,  curses.COLOR_WHITE,   -1)
    curses.init_pair(8,  curses.COLOR_BLUE,    -1)
    curses.init_pair(9,  curses.COLOR_GREEN,   -1)

def draw_map(stdscr, dungeon: Dungeon, player: Player):
    for x in range(MAP_W):
        for y in range(MAP_H):
            sx, sy = x, y
            if sy >= curses.LINES - 8 or sx >= curses.COLS: continue
            tile = dungeon.tiles[x][y]
            ch, _ = TILE_CHARS.get(tile, ('?', 0))
            if dungeon.visible[x][y]:
                attr = curses.color_pair(1)
                if tile == TileType.WALL:
                    attr = curses.color_pair(1) | curses.A_DIM
                elif tile in (TileType.STAIRS_DOWN, TileType.STAIRS_UP):
                    attr = curses.color_pair(3) | curses.A_BOLD
                try: stdscr.addch(sy, sx, ch, attr)
                except curses.error: pass
            elif dungeon.explored[x][y]:
                attr = curses.color_pair(2) | curses.A_DIM
                try: stdscr.addch(sy, sx, ch, attr)
                except curses.error: pass

def draw_items(stdscr, dungeon: Dungeon):
    for item in dungeon.items:
        x, y = item.pos.x, item.pos.y
        if dungeon.visible[x][y]:
            attr = curses.color_pair(3) | curses.A_BOLD
            if item.item_type == ItemType.POTION:  attr = curses.color_pair(5) | curses.A_BOLD
            elif item.item_type == ItemType.WEAPON: attr = curses.color_pair(4) | curses.A_BOLD
            elif item.item_type == ItemType.ARMOR:  attr = curses.color_pair(8) | curses.A_BOLD
            try: stdscr.addch(y, x, item.symbol, attr)
            except curses.error: pass

def draw_entities(stdscr, dungeon: Dungeon):
    for e in dungeon.entities:
        if not e.alive: continue
        x, y = e.pos.x, e.pos.y
        if dungeon.visible[x][y]:
            try: stdscr.addch(y, x, e.symbol, curses.color_pair(e.color_pair) | curses.A_BOLD)
            except curses.error: pass

def draw_player(stdscr, player: Player):
    try: stdscr.addch(player.pos.y, player.pos.x, '@', curses.color_pair(1) | curses.A_BOLD)
    except curses.error: pass

def draw_hud(stdscr, player: Player):
    h, w = stdscr.getmaxyx()
    base_y = h - 8

    try: stdscr.addstr(base_y, 0, '─' * min(w-1, 80), curses.color_pair(8))
    except curses.error: pass

    hp_pct  = player.hp / player.max_hp
    bar_len = 20
    filled  = int(hp_pct * bar_len)
    bar     = '#' * filled + '-' * (bar_len - filled)
    hp_col  = curses.color_pair(9) if hp_pct > 0.5 else (curses.color_pair(3) if hp_pct > 0.25 else curses.color_pair(4))
    try:
        stdscr.addstr(base_y+1, 0, f"HP [{bar}] {player.hp}/{player.max_hp}", hp_col)
        stdscr.addstr(base_y+1, 32, f"LVL:{player.level}  XP:{player.xp}/{player.xp_next}  Gold:{player.gold}  Floor:{player.floor}", curses.color_pair(3))
    except curses.error: pass

    wpn = player.equipped_weapon.name if player.equipped_weapon else "Fists"
    arm = player.equipped_armor.name  if player.equipped_armor  else "None"
    try:
        stdscr.addstr(base_y+2, 0,
            f"ATK:{player.total_attack()} DEF:{player.total_defense()}  Weapon:{wpn}  Armor:{arm}",
            curses.color_pair(1))
    except curses.error: pass

    for i, msg in enumerate(player.messages[-5:]):
        col = curses.color_pair(1)
        if "hit" in msg or "damage" in msg: col = curses.color_pair(4)
        if "Level up" in msg or "Gold" in msg: col = curses.color_pair(3) | curses.A_BOLD
        if "dead" in msg or "kill" in msg or "slay" in msg: col = curses.color_pair(6) | curses.A_BOLD
        try: stdscr.addstr(base_y + 3 + i, 0, msg[:w-1], col)
        except curses.error: pass

    try:
        hint = "[arrows/wasd] Move  [g] Grab  [i] Inventory  [e] Equip  [u] Use  [>] Descend  [?] Help  [q] Quit"
        stdscr.addstr(h-1, 0, hint[:w-1], curses.color_pair(8) | curses.A_DIM)
    except curses.error: pass

# ─── Inventory Screen ─────────────────────────────────────────────────────────

def show_inventory(stdscr, player: Player, mode="view") -> Optional[Item]:
    h, w = stdscr.getmaxyx()
    stdscr.clear()
    title = "INVENTORY" if mode == "view" else ("EQUIP ITEM" if mode == "equip" else "USE ITEM")
    try:
        stdscr.addstr(0, w//2 - len(title)//2, title, curses.color_pair(3) | curses.A_BOLD)
        stdscr.addstr(1, 0, '─' * (w-1), curses.color_pair(8))
    except curses.error: pass

    if not player.inventory:
        try: stdscr.addstr(3, 2, "Your pack is empty.", curses.color_pair(1))
        except curses.error: pass
        stdscr.refresh()
        stdscr.getch()
        return None

    for i, item in enumerate(player.inventory[:20]):
        label   = chr(ord('a') + i)
        eq_mark = ""
        if item == player.equipped_weapon: eq_mark = " (W)"
        if item == player.equipped_armor:  eq_mark = " (A)"
        line = f" {label}) {item.symbol} {item.name}{eq_mark}"
        if item.attack:   line += f"  +{item.attack} ATK"
        if item.defense:  line += f"  +{item.defense} DEF"
        if item.heal:     line += f"  Heals {item.heal} HP"
        if item.item_type == ItemType.GOLD: line += f"  ({item.value} gp)"
        col = curses.color_pair(3) if eq_mark else curses.color_pair(1)
        try: stdscr.addstr(3 + i, 0, line[:w-1], col)
        except curses.error: pass

    try:
        stdscr.addstr(h-2, 0, "Press letter to select, ESC to cancel.", curses.color_pair(8) | curses.A_DIM)
    except curses.error: pass
    stdscr.refresh()

    while True:
        key = stdscr.getch()
        if key == 27: return None
        if ord('a') <= key <= ord('z'):
            idx = key - ord('a')
            if idx < len(player.inventory):
                return player.inventory[idx]

# ─── Help Screen ──────────────────────────────────────────────────────────────

def show_help(stdscr):
    lines = [
        "=== ROGUELIKE DUNGEON CRAWLER ===",
        "",
        "MOVEMENT",
        "  Arrow keys / WASD       -- Move",
        "  Numpad 7/9/1/3          -- Diagonal movement",
        "",
        "ACTIONS",
        "  g   -- Pick up item",
        "  i   -- View inventory",
        "  e   -- Equip weapon or armor",
        "  u   -- Use item (potion, scroll)",
        "  d   -- Drop item",
        "  >   -- Descend stairs (stand on >)",
        "  <   -- Ascend stairs  (stand on <)",
        "",
        "COMBAT",
        "  Walk into an enemy to attack",
        "  Enemies move when you move",
        "",
        "TIPS",
        "  Explore rooms for items",
        "  Dragons appear on floor 7+",
        "  Deeper floors = tougher enemies + better loot",
        "  Reach floor 10 to win!",
        "",
        "Press any key to return...",
    ]
    h, w = stdscr.getmaxyx()
    stdscr.clear()
    for i, line in enumerate(lines):
        col = curses.color_pair(3) | curses.A_BOLD if '===' in line else curses.color_pair(1)
        if line.startswith("  "): col = curses.color_pair(8)
        try: stdscr.addstr(i+1, 2, line[:w-3], col)
        except curses.error: pass
    stdscr.refresh()
    stdscr.getch()

# ─── Game Over / Win Screen ───────────────────────────────────────────────────

