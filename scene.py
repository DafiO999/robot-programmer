"""Поле игры: маленькая 3D-сцена в изометрическом стиле, нарисованная крупными пикселями.

Сцена собирается из фигур холста: заливку делает сам Tk, поэтому перерисовка быстрая,
а при сдвиге поля фигуры просто переносятся без перерисовки. Камера смотрит под углом
сверху: её можно сдвигать, вращать, наклонять и приближать мышью.
"""

from collections import deque
import math
import time
import tkinter as tk

from theme import ACCENT, BORDER, EDITOR, FAINT, MUTED, PANEL, TEXT


SCENE = "scene"           # метка всех фигур сцены на холсте
PULSE_MS = 30
STEP_FRAMES = 4           # сколько кадров вспыхивает один штрих подсказки
REST_FRAMES = 20          # пауза перед тем, как штрих снова выйдет от робота

YAW = math.radians(45)    # поворот камеры вокруг вертикали
PITCH = math.radians(30)  # наклон камеры: 30° даёт классическую изометрию 2:1
PITCH_LIMITS = (math.radians(12), math.radians(80))
ZOOM_LIMITS = (0.5, 4.0)
ZOOM_STEP = 1.2
MOVE_MS = 150             # за сколько робот переезжает на соседнюю клетку или поворачивается
FRAME_MS = 15
HELP = "ЛКМ — сдвиг · ПКМ — поворот · колесо — масштаб"

# Высоты и размеры заданы в долях клетки. У призмы три цвета: верх, левая и правая грань.
WALL_HEIGHT = 0.3
ROBOT_TOP = 0.36
OUTLINE = "#1f2030"
GROUT = "#262838"
FLOOR = ("#2f3147", "#34374f")
SPECK = "#3d405b"
WALL = ("#5a5e86", "#45496b", "#363851")
WALL_INNER = "#646a95"
MORTAR = "#2f3147"
GOAL = "#3f6556"
ROBOT = ("#f4f1de", "#cfcbb4", "#a9a690")
SEAM = "#a9a690"
TREAD = ("#3d405b", "#2f3147", "#272939")
VISOR = ("#81b29a", "#5f8f7a", "#4f7a68")
EYE = (TEXT, TEXT, TEXT)
STALK = ("#8a8ca3", "#6c6e87", "#55576e")
LAMP = ("#e07a5f", "#c0654d", "#a35440")
PARCEL = ("#f2cc8f", "#e07a5f", "#b05f48")
TAPE = ("#f4f1de", "#d9cfb4", "#c4b89a")
BATTERY = ("#81b29a", "#5f8f7a", "#4f7a68")
BAND = ("#3f6556", "#35584a", "#2c4a3e")
CAP = ("#f4f1de", "#cfcbb4", "#a9a690")
STEEL = ("#8a8ca3", "#50547a", "#3d405b")
RUST = ("#e07a5f", "#b05f48", "#8a4a38")
GOLD = ("#f2cc8f", "#d9a86a", "#b98a52")
HOLE = (OUTLINE, OUTLINE, OUTLINE)

# Части предмета: сдвиг от центра клетки, размер, нижняя и верхняя высота, цвета, вид.
# solid — с обводкой, flat — без обводки, band — только боковые грани (поясок вокруг части).
ITEM_PARTS = {
    "посылка": [(0, 0, 0.42, 0.42, 0, 0.3, PARCEL, "solid"),
                (0, 0, 0.08, 0.42, 0.3, 0.305, TAPE, "flat"),
                (0, 0, 0.42, 0.08, 0.3, 0.305, TAPE, "flat"),
                (0, 0.2125, 0.08, 0.005, 0, 0.3, TAPE, "flat"),
                (0, -0.2125, 0.08, 0.005, 0, 0.3, TAPE, "flat"),
                (0.2125, 0, 0.005, 0.08, 0, 0.3, TAPE, "flat"),
                (-0.2125, 0, 0.005, 0.08, 0, 0.3, TAPE, "flat")],
    "батарея": [(0, 0, 0.22, 0.22, 0, 0.38, BATTERY, "solid"),
                (0, 0, 0.235, 0.235, 0.12, 0.17, BAND, "band"),
                (0, 0, 0.1, 0.1, 0.38, 0.45, CAP, "solid")],
    "лом": [(-0.1, 0.08, 0.4, 0.14, 0, 0.1, STEEL, "solid"),
            (0.12, -0.1, 0.14, 0.14, 0, 0.26, RUST, "solid"),
            (0.12, 0.14, 0.08, 0.08, 0, 0.06, STEEL, "solid")],
    "ключ": [(-0.14, 0, 0.24, 0.24, 0, 0.1, GOLD, "solid"),
             (-0.14, 0, 0.08, 0.08, 0.1, 0.105, HOLE, "flat"),
             (0.1, 0, 0.34, 0.08, 0, 0.1, GOLD, "solid"),
             (0.22, 0.08, 0.08, 0.1, 0, 0.1, GOLD, "solid")],
}

# Части робота в его собственных осях: вперёд, вбок, длина, ширина, высоты, цвета, вид, деталь.
ROBOT_PARTS = [
    (0, -0.19, 0.56, 0.14, 0, 0.12, TREAD, "solid", "grooves"),
    (0, 0.19, 0.56, 0.14, 0, 0.12, TREAD, "solid", "grooves"),
    (0, 0, 0.4, 0.4, 0.06, ROBOT_TOP, ROBOT, "solid", "seam"),
    # Визор выступает вперёд и выше корпуса, поэтому направление видно с любой стороны.
    (0.22, 0, 0.1, 0.26, 0.22, 0.4, VISOR, "solid", None),
    (0.2725, -0.06, 0.005, 0.05, 0.3, 0.35, EYE, "flat", None),
    (0.2725, 0.06, 0.005, 0.05, 0.3, 0.35, EYE, "flat", None),
]
ANTENNA = [
    (-0.08, 0, 0.04, 0.04, ROBOT_TOP, 0.5, STALK, "flat", None),
    (-0.08, 0, 0.08, 0.08, 0.5, 0.56, LAMP, "solid", None),
]


def mix(back, front, amount):
    """Смешивает два цвета #rrggbb: amount=0 даёт back, amount=1 даёт front."""
    a, b = int(back[1:], 16), int(front[1:], 16)
    return "#" + "".join(
        f"{round(((a >> shift) & 255) * (1 - amount) + ((b >> shift) & 255) * amount):02x}"
        for shift in (16, 8, 0)
    )


def point_at(points, distance):
    """Точка на ломаной на заданном расстоянии от её начала."""
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = abs(x2 - x1) + abs(y2 - y1)
        if distance <= length:
            return x1 + (x2 - x1) * distance / length, y1 + (y2 - y1) * distance / length
        distance -= length
    return points[-1]


def cut(points, start, end):
    """Кусок ломаной между двумя расстояниями, вместе с углами внутри него."""
    corners, walked = [], 0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        walked += abs(x2 - x1) + abs(y2 - y1)
        if start < walked < end:
            corners.append((x2, y2))
    return [point_at(points, start), *corners, point_at(points, end)]


class Painter:
    """Рисует фигуры сцены на холсте. Толщина линий растёт вместе с масштабом."""

    def __init__(self, canvas, thickness):
        self.canvas = canvas
        self.thickness = thickness

    def polygon(self, points, color, outline=""):
        self.canvas.create_polygon(*(value for point in points for value in point), fill=color,
                                   outline=outline, width=self.thickness, tags=SCENE)

    def line(self, start, end, color):
        self.canvas.create_line(*start, *end, fill=color, width=self.thickness, tags=SCENE)

    def dot(self, point, color, size=1.0):
        half = self.thickness * size
        x, y = point
        self.canvas.create_rectangle(x - half, y - half, x + half, y + half, fill=color, width=0, tags=SCENE)


class Field(tk.Canvas):
    def __init__(self, parent, typeface):
        super().__init__(parent, bg=EDITOR, highlightthickness=2, highlightbackground=BORDER,
                         width=1, height=1, cursor="fleur")
        self.board = None
        self.trail = []
        self.phase = 0
        self.yaw, self.pitch, self.zoom = YAW, PITCH, 1.0
        self.pan = [0.0, 0.0]
        self.origin = (0.0, 0.0)
        self.pending = None
        self.turning = None
        self.pose = None          # где робот нарисован сейчас: x, y и угол
        self.motion = None        # плавный переход: откуда, куда и когда начался
        self.moving = None
        self.grabbed = None
        self.dot = self.create_line(0, 0, 0, 0, state="hidden", capstyle="projecting")
        self.help = self.create_text(10, 0, anchor="sw", text=HELP, fill=FAINT, font=typeface)

        self.bind("<Configure>", self.request)
        for button in (1, 2, 3):
            self.bind(f"<ButtonPress-{button}>", self.grab)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<Shift-B1-Motion>", self.turn)
        self.bind("<B2-Motion>", self.turn)
        self.bind("<B3-Motion>", self.turn)
        self.bind("<Double-Button-1>", lambda event: self.reset_view(keep_angle=False))
        self.bind("<MouseWheel>", lambda event: self.zoom_at(event.x, event.y, event.delta > 0))
        self.bind("<Button-4>", lambda event: self.zoom_at(event.x, event.y, True))
        self.bind("<Button-5>", lambda event: self.zoom_at(event.x, event.y, False))
        self.job = self.after(PULSE_MS, self.pulse)
        self.bind("<Destroy>", self.stop, add="+")

    def stop(self, event=None):
        for job in (self.job, self.pending, self.turning, self.moving):
            if job is not None:
                self.after_cancel(job)

    def show(self, board, state, task="reach", requires=None, animate=False):
        """Показывает состояние. При animate робот плавно доезжает и доворачивается до него."""
        if board is not self.board:
            self.reset_view(keep_angle=True, redraw=False)
            animate = False
        x, y = state.position
        target = (x + 0.5, y + 0.5, state.direction * math.pi / 2)
        start = self.pose
        self.board = board
        self.state = state
        self.task = task
        self.requires = requires
        if self.moving is not None:
            self.after_cancel(self.moving)
            self.moving = None
        if animate and start is not None and start != target:
            # Угол берётся по короткой дуге: поворот налево не превращается в три поворота направо.
            turn = (target[2] - start[2] + math.pi) % math.tau - math.pi
            self.motion = (start, (target[0], target[1], start[2] + turn), time.perf_counter())
            self.glide()
        else:
            self.pose = target
            self.request()

    def glide(self):
        start, end, began = self.motion
        progress = min(1.0, (time.perf_counter() - began) * 1000 / MOVE_MS)
        eased = progress * progress * (3 - 2 * progress)
        self.pose = tuple(a + (b - a) * eased for a, b in zip(start, end))
        self.draw()
        if progress < 1:
            self.moving = self.after(FRAME_MS, self.glide)
        else:
            self.moving = None
            self.pose = (end[0], end[1], end[2] % math.tau)

    # --- Камера ---

    def request(self, event=None):
        """Перерисовка откладывается до простоя, чтобы движения мыши не копились."""
        if self.pending is None:
            self.pending = self.after_idle(self.draw)

    def reset_view(self, keep_angle=False, redraw=True):
        self.zoom = 1.0
        self.pan = [0.0, 0.0]
        if not keep_angle:
            self.yaw, self.pitch = YAW, PITCH
        if redraw:
            self.request()

    def grab(self, event):
        self.focus_set()
        self.grabbed = (event.x, event.y)

    def moved(self, event):
        if self.grabbed is None:
            self.grabbed = (event.x, event.y)
        dx, dy = event.x - self.grabbed[0], event.y - self.grabbed[1]
        self.grabbed = (event.x, event.y)
        return dx, dy

    def drag(self, event):
        """Сдвиг переносит готовые фигуры: сцену не нужно рисовать заново."""
        dx, dy = self.moved(event)
        self.pan[0] += dx
        self.pan[1] += dy
        if self.board is None:
            return
        self.origin = (self.origin[0] + dx, self.origin[1] + dy)
        self.move(SCENE, dx, dy)
        self.move(self.dot, dx, dy)
        self.trail = [([value + (dx if index % 2 == 0 else dy) for index, value in enumerate(points)], color)
                      for points, color in self.trail]

    def turn(self, event):
        dx, dy = self.moved(event)
        self.yaw -= dx * 0.01
        self.pitch = min(max(self.pitch - dy * 0.006, PITCH_LIMITS[0]), PITCH_LIMITS[1])
        self.request()

    def rotate(self, quarter):
        """Плавный поворот на 90° по кнопке."""
        if self.turning is not None:
            self.after_cancel(self.turning)
        start, target = self.yaw, round((self.yaw - YAW) / (math.pi / 2) + quarter) * math.pi / 2 + YAW
        frames = 8

        def frame(index=1):
            progress = index / frames
            self.yaw = start + (target - start) * (1 - (1 - progress) ** 2)
            self.request()
            self.turning = self.after(25, frame, index + 1) if index < frames else None

        frame()

    def zoom_at(self, x, y, closer):
        """Приближение к точке под курсором: она остаётся на месте."""
        old = self.zoom
        self.zoom = min(max(old * (ZOOM_STEP if closer else 1 / ZOOM_STEP), ZOOM_LIMITS[0]), ZOOM_LIMITS[1])
        factor = self.zoom / old
        width, height = self.winfo_width(), self.winfo_height()
        for axis, (pointer, size) in enumerate(((x, width), (y, height))):
            offset = pointer - size / 2
            self.pan[axis] = offset - (offset - self.pan[axis]) * factor
        self.request()

    def zoom_step(self, closer):
        self.zoom_at(self.winfo_width() / 2, self.winfo_height() / 2, closer)

    def project(self, x, y, z=0.0):
        dx, dy = x - self.center[0], y - self.center[1]
        u = dx * self.cos - dy * self.sin
        v = dx * self.sin + dy * self.cos
        return self.origin[0] + u * self.scale, self.origin[1] + (v * self.sin_pitch - z * self.cos_pitch) * self.scale

    def depth(self, x, y):
        """Чем больше число, тем ближе точка к зрителю."""
        return (x - self.center[0]) * self.sin + (y - self.center[1]) * self.cos

    # --- Маршрут подсказки ---

    def path(self, start, end):
        """Кратчайший путь по свободным клеткам, без стартовой клетки."""
        previous = {start: None}
        queue = deque([start])
        while queue:
            cell = queue.popleft()
            if cell == end:
                break
            x, y = cell
            for step in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
                column, row = step
                if (step not in previous and 0 <= row < len(self.board)
                        and 0 <= column < len(self.board[row]) and self.board[row][column] != "#"):
                    previous[step] = cell
                    queue.append(step)
        if end not in previous:
            return []
        cells = []
        while end != start:
            cells.append(end)
            end = previous[end]
        return cells[::-1]

    def legs(self):
        """Отрезки подсказки: от робота к нужному предмету, от предмета к цели."""
        goal = next(((x, y) for y, row in enumerate(self.board)
                     for x, cell in enumerate(row) if cell == "G"), None)
        robot = self.state.position
        wanted = {"deliver": self.requires, "key": "ключ"}.get(self.task)
        if wanted is None:
            return [(robot, goal, MUTED)] if goal else []
        if self.state.carrying == wanted:
            return [(robot, goal, MUTED)] if self.task == "deliver" and goal else []
        if self.task == "deliver" and self.state.items.get(goal) == wanted:
            return []
        spots = [spot for spot, item in self.state.items.items() if item == wanted and spot != goal]
        if not spots:
            return []
        item = min(spots, key=lambda spot: abs(spot[0] - robot[0]) + abs(spot[1] - robot[1]))
        route = [(robot, item, ACCENT)]
        if self.task == "deliver" and goal:
            route.append((item, goal, MUTED))
        return route

    # --- Рисование ---

    def box(self, painter, x0, y0, x1, y1, bottom, top, colors, style="solid"):
        """Призма: видимые боковые грани и верх. Возвращает нижние рёбра видимых граней."""
        outline = style == "solid"
        project = self.project
        sides = []
        for (nx, ny), (a, b) in (((1, 0), ((x1, y0), (x1, y1))), ((-1, 0), ((x0, y1), (x0, y0))),
                                 ((0, 1), ((x1, y1), (x0, y1))), ((0, -1), ((x0, y0), (x1, y0)))):
            if nx * self.sin + ny * self.cos <= 1e-6:
                continue
            points = [project(*a, bottom), project(*b, bottom), project(*b, top), project(*a, top)]
            painter.polygon(points, colors[1] if nx * self.cos - ny * self.sin < 0 else colors[2],
                           OUTLINE if outline else "")
            sides.append((a, b))
        if style == "band":
            return sides
        roof = [project(x0, y0, top), project(x1, y0, top), project(x1, y1, top), project(x0, y1, top)]
        painter.polygon(roof, colors[0], OUTLINE if outline else "")
        return sides

    def turned(self, painter, x, y, length, width, angle, bottom, top, colors, style="solid"):
        """Призма с центром (x, y), повёрнутая на angle: длина идёт вдоль направления angle."""
        outline = OUTLINE if style == "solid" else ""
        fx, fy = math.cos(angle), math.sin(angle)
        half_length, half_width = length / 2, width / 2
        corners = [(x + fx * a - fy * b, y + fy * a + fx * b)
                   for a, b in ((-half_length, -half_width), (half_length, -half_width),
                                (half_length, half_width), (-half_length, half_width))]
        normals = ((fy, -fx), (fx, fy), (-fy, fx), (-fx, -fy))
        project = self.project
        sides = []
        for index, (nx, ny) in enumerate(normals):
            if nx * self.sin + ny * self.cos <= 1e-6:
                continue
            a, b = corners[index], corners[(index + 1) % 4]
            points = [project(*a, bottom), project(*b, bottom), project(*b, top), project(*a, top)]
            painter.polygon(points, colors[1] if nx * self.cos - ny * self.sin < 0 else colors[2], outline)
            sides.append((a, b))
        if style != "band":
            painter.polygon([project(cx, cy, top) for cx, cy in corners], colors[0], outline)
        return sides

    def square(self, x, y, inset, z=0.0):
        return [self.project(x + inset, y + inset, z), self.project(x + 1 - inset, y + inset, z),
                self.project(x + 1 - inset, y + 1 - inset, z), self.project(x + inset, y + 1 - inset, z)]

    def floor(self, painter, x, y, cell):
        painter.polygon(self.square(x, y, 0), GROUT)
        painter.polygon(self.square(x, y, 0.05), FLOOR[(x + y) % 2])
        # Пара светлых крапинок в постоянных для клетки местах.
        seed = (x * 73 + y * 151) % 97
        for k in range(2):
            fx = 0.2 + ((seed * (k + 3)) % 60) / 100
            fy = 0.2 + ((seed * (k + 7)) % 60) / 100
            painter.dot(self.project(x + fx, y + fy), SPECK)
        if cell == "G":
            painter.polygon(self.square(x, y, 0.12), GOAL, MUTED)
            painter.polygon(self.square(x, y, 0.36), MUTED)
            painter.dot(self.project(x + 0.5, y + 0.5), TEXT, 1.5)

    def wall(self, painter, x, y):
        sides = self.box(painter, x, y, x + 1, y + 1, 0, WALL_HEIGHT, WALL)
        painter.polygon(self.square(x, y, 0.14, WALL_HEIGHT), WALL_INNER)
        middle = WALL_HEIGHT / 2
        # Кирпичная кладка: шов посередине и вертикальные швы со сдвигом.
        for (ax, ay), (bx, by) in sides:
            painter.line(self.project(ax, ay, middle), self.project(bx, by, middle), MORTAR)
            for share, low, high in ((0.5, middle, WALL_HEIGHT), (0.25, 0, middle), (0.75, 0, middle)):
                px, py = ax + (bx - ax) * share, ay + (by - ay) * share
                painter.line(self.project(px, py, low), self.project(px, py, high), MORTAR)

    def parts(self, painter, parts, angle=0.0):
        """Рисует части предмета от дальних к ближним."""
        for part in sorted(parts, key=lambda part: self.depth(part[0], part[1])):
            x, y, length, width, bottom, top, colors, style, detail = part[:9]
            sides = self.turned(painter, x, y, length, width, angle, bottom, top, colors, style)
            if detail:
                detail(painter, sides, part)

    def item(self, painter, name, x, y, scale=1.0, lift=0.0, angle=0.0):
        fx, fy = math.cos(angle), math.sin(angle)
        self.parts(painter, [
            (x + (dx * fx - dy * fy) * scale, y + (dx * fy + dy * fx) * scale, size_x * scale, size_y * scale,
             lift + bottom * scale, lift + top * scale, colors, style, None)
            for dx, dy, size_x, size_y, bottom, top, colors, style in ITEM_PARTS[name]
        ], angle)

    def robot(self, painter, x, y, angle, carrying):
        fx, fy = math.cos(angle), math.sin(angle)

        def place(forward, side):
            return x + forward * fx - side * fy, y + forward * fy + side * fx

        def seam(painter, sides, part):
            for (ax, ay), (bx, by) in sides:
                painter.line(self.project(ax, ay, 0.2), self.project(bx, by, 0.2), SEAM)

        def grooves(painter, sides, part):
            for forward in (-0.16, 0, 0.16):
                side = part[9]
                start, end = place(forward, side - 0.06), place(forward, side + 0.06)
                painter.line(self.project(*start, part[5]), self.project(*end, part[5]), OUTLINE)

        details = {"seam": seam, "grooves": grooves, None: None}
        parts = [(*place(forward, side), length, width, bottom, top, colors, style, details[detail], side)
                 for forward, side, length, width, bottom, top, colors, style, detail
                 in ROBOT_PARTS + ([] if carrying else ANTENNA)]
        self.parts(painter, parts, angle)
        if carrying:
            self.item(painter, carrying, x - fx * 0.04, y - fy * 0.04, scale=0.6, lift=ROBOT_TOP, angle=angle)

    def draw(self):
        self.pending = None
        if not self.board:
            return
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        rows, columns = len(self.board), max(map(len, self.board))
        diagonal = math.hypot(columns, rows)
        fit = min(width * 0.92 / diagonal, height * 0.92 / (diagonal * math.sin(PITCH) + 0.8))
        self.scale = fit * self.zoom
        self.center = (columns / 2, rows / 2)
        self.origin = (width / 2 + self.pan[0], height / 2 + self.pan[1])
        self.cos, self.sin = math.cos(self.yaw), math.sin(self.yaw)
        self.cos_pitch, self.sin_pitch = math.cos(self.pitch), math.sin(self.pitch)

        self.delete(SCENE)
        painter = Painter(self, max(1, round(self.scale / 40)))
        cells = [(x, y, cell) for y, row in enumerate(self.board) for x, cell in enumerate(row)]
        for x, y, cell in cells:
            if cell != "#":
                self.floor(painter, x, y, cell)
        # Стены, предметы и робот рисуются от дальних к ближним. Робот может быть между
        # клетками, поэтому он встаёт в очередь по своей точке; на своей клетке — поверх предмета.
        scenery = []
        for x, y, cell in cells:
            depth = self.depth(x + 0.5, y + 0.5)
            if cell == "#":
                scenery.append((depth, 0, lambda x=x, y=y: self.wall(painter, x, y)))
            if (x, y) in self.state.items:
                name = self.state.items[x, y]
                scenery.append((depth, 0, lambda x=x, y=y, name=name: self.item(painter, name, x + 0.5, y + 0.5)))
        rx, ry, angle = self.pose
        scenery.append((self.depth(rx, ry), 1,
                        lambda: self.robot(painter, rx, ry, angle, self.state.carrying)))
        for _, _, paint in sorted(scenery, key=lambda entry: entry[:2]):
            paint()

        # Подсказка, штрих и конфетти лежат поверх сцены.
        self.tag_lower(SCENE)
        self.coords(self.help, 10, height - 8)

        # Штрих подсказки рисуется поверх сцены.
        self.trail = []
        dash, gap = 3 / 16, 3 / 16
        for start, end, color in self.legs():
            points = [(x + 0.5, y + 0.5) for x, y in (start, *self.path(start, end))]
            length = len(points) - 1
            distance = 0.5
            while distance + dash <= length - 0.5 + 1e-9:
                piece = [self.project(px, py) for px, py in cut(points, distance, distance + dash)]
                self.trail.append(([value for point in piece for value in point], color))
                distance += dash + gap
        self.itemconfigure(self.dot, width=max(2, round(self.scale / 12)))
        self.pulse(advance=False)

    def pulse(self, advance=True):
        """Штрихи пути по одному вспыхивают и гаснут, от робота к цели."""
        if advance:
            self.phase += 1
            self.job = self.after(PULSE_MS, self.pulse)
            if not self.trail or not self.winfo_viewable():
                return
        if not self.trail:
            self.itemconfigure(self.dot, state="hidden")
            return
        index, frame = divmod(self.phase % (len(self.trail) * STEP_FRAMES + REST_FRAMES), STEP_FRAMES)
        if index >= len(self.trail):
            self.itemconfigure(self.dot, state="hidden")
            return
        points, color = self.trail[index]
        glow = math.sin(math.pi * (frame + 0.5) / STEP_FRAMES)
        self.coords(self.dot, *points)
        self.itemconfigure(self.dot, fill=mix(PANEL, color, 0.3 + 0.7 * glow), state="normal")
