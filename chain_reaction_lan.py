"""
Chain Reaction - LAN Multiplayer  (responsive layout)
------------------------------------------------------
Host:  Run the game, click "Host Game", share your IP with the other player.
Join:  Run the game, click "Join Game", enter the host's IP, connect.
Both players play on their own machines over the same LAN (or localhost for testing).
Supports 2 players over the network (Player 1 = host, Player 2 = client).
"""

import tkinter as tk
from tkinter import font as tkfont, simpledialog, messagebox
import math, random, copy, socket, threading, json, queue
from collections import deque

# ── Font ──────────────────────────────────────────────────────
FONT_FAMILY = "DejaVu Sans Mono"

# ── Board dimensions (fixed logical size) ────────────────────
ROWS, COLS = 9, 6

# ── Network ───────────────────────────────────────────────────
PORT       = 55555
ANIM_DELAY = 40
PULSE_MS   = 30

PLAYERS = [
    ("Player 1", "#FF4757", "#FF6B81", "#AA2233"),
    ("Player 2", "#2ED573", "#7BED9F", "#1A8844"),
    ("Player 3", "#1E90FF", "#70A1FF", "#1155AA"),
    ("Player 4", "#FFA502", "#FFD32A", "#AA6600"),
]

# ── Responsive layout helper ──────────────────────────────────
def compute_layout(root):
    """
    Returns a dict with all size-dependent constants scaled to fit
    the current screen.  Called once per game window creation.

    Reserved vertical space (px) = title + net-label + status +
                                    score-row + button-row + padding
    """
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()

    # Leave some breathing room around the window
    max_w = int(sw * 0.92)
    max_h = int(sh * 0.88)

    # Fixed chrome height (title bar + UI widgets outside the canvas)
    CHROME_H = 180   # approximate pixels used by labels/buttons

    # Compute the largest cell_size that fits both axes
    cell_by_w = (max_w - 12) // COLS        # 12 = 2*PADDING
    cell_by_h = (max_h - CHROME_H - 12) // ROWS

    cell = max(32, min(cell_by_w, cell_by_h, 96))   # clamp 32..96

    padding   = max(4, cell // 14)
    W         = COLS * cell + 2 * padding
    H         = ROWS * cell + 2 * padding

    # Font sizes scale with cell size (base cell = 80)
    scale     = cell / 80.0
    def fs(base): return max(7, int(base * scale))

    return dict(
        CELL_SIZE = cell,
        PADDING   = padding,
        W         = W,
        H         = H,
        FS_TITLE  = fs(20),
        FS_NET    = fs(9),
        FS_STATUS = fs(12),
        FS_SCORE  = fs(10),
        FS_BTN    = fs(10),
        FS_FLASH  = fs(14),
        FS_WIN    = fs(26),
        FS_CDOWN  = fs(13),
        FS_START_TITLE = fs(22),
        FS_START_SUB   = fs(11),
        FS_START_BTN   = fs(13),
        FS_START_BTN2  = fs(12),
        FS_WAIT_LBL    = fs(12),
        FS_WAIT_IP     = fs(18),
    )


# ── Helpers ───────────────────────────────────────────────────
def critical_mass(r, c):
    corners = (r in (0, ROWS-1)) and (c in (0, COLS-1))
    edge    = (r in (0, ROWS-1)) or (c in (0, COLS-1))
    return 2 if corners else (3 if edge else 4)

def neighbours(r, c):
    for dr, dc in ((-1,0),(1,0),(0,-1),(0,1)):
        nr, nc = r+dr, c+dc
        if 0 <= nr < ROWS and 0 <= nc < COLS:
            yield nr, nc

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"


# ── Network Layer ─────────────────────────────────────────────
class NetworkManager:
    def __init__(self):
        self.sock       = None
        self.conn       = None
        self.recv_queue = queue.Queue()
        self.connected  = False

    def start_server(self, on_connected_cb, on_fail_cb=None):
        bound_port = None
        for port in range(PORT, PORT + 10):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except AttributeError:
                    pass
                s.bind(("", port))
                s.listen(1)
                self.server_sock = s
                bound_port = port
                break
            except OSError:
                try: s.close()
                except: pass
        if bound_port is None:
            msg = (f"Could not bind to any port in range {PORT}-{PORT+9}.\n"
                   f"Run:  fuser -k {PORT}/tcp  and try again.")
            if on_fail_cb:
                on_fail_cb(msg)
            else:
                raise OSError(msg)
            return
        self._bound_port = bound_port
        def accept():
            try:
                conn, addr = self.server_sock.accept()
                self.conn = conn
                self.connected = True
                on_connected_cb(addr[0])
                self._recv_loop(conn)
            except:
                pass
        threading.Thread(target=accept, daemon=True).start()

    def connect_to(self, host, on_connected_cb, on_fail_cb):
        def do_connect():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(8)
                s.connect((host, PORT))
                s.settimeout(None)
                self.conn = s
                self.connected = True
                on_connected_cb(host)
                self._recv_loop(s)
            except Exception as e:
                on_fail_cb(str(e))
        threading.Thread(target=do_connect, daemon=True).start()

    def send(self, msg: dict):
        if self.conn and self.connected:
            try:
                self.conn.sendall((json.dumps(msg) + "\n").encode())
            except:
                self.connected = False

    def _recv_loop(self, sock):
        buf = b""
        while self.connected:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        self.recv_queue.put(json.loads(line.decode()))
                    except:
                        pass
            except:
                break
        self.connected = False
        self.recv_queue.put({"type": "disconnected"})

    def close(self):
        self.connected = False
        for attr in ("conn", "server_sock"):
            try:
                obj = getattr(self, attr, None)
                if obj: obj.close()
            except:
                pass


# ── Orb ───────────────────────────────────────────────────────
class Orb:
    def __init__(self, canvas, cx, cy, radius, fill, glow, tag):
        self.canvas  = canvas
        self._cx     = cx
        self._cy     = cy
        self._base_r = radius
        g = canvas.create_oval(cx-radius-4, cy-radius-4,
                               cx+radius+4, cy+radius+4,
                               fill=glow, outline="", tags=tag)
        c = canvas.create_oval(cx-radius, cy-radius,
                               cx+radius, cy+radius,
                               fill=fill, outline="white", width=1, tags=tag)
        h = canvas.create_oval(cx-radius//2, cy-radius//2-2,
                               cx, cy+2,
                               fill="white", outline="", tags=tag)
        self.ids = [g, c, h]

    def delete(self):
        for i in self.ids:
            self.canvas.delete(i)

    def pulse(self, beat):
        dr = int(3 * math.sin(beat * math.pi))
        r  = self._base_r + dr
        cx, cy = self._cx, self._cy
        self.canvas.coords(self.ids[0], cx-r-4, cy-r-4, cx+r+4, cy+r+4)
        self.canvas.coords(self.ids[1], cx-r,   cy-r,   cx+r,   cy+r)


# ── Main Game ─────────────────────────────────────────────────
class ChainReaction:
    def __init__(self, root, num_players=2, my_index=0, net=None, opponent_name="Opponent"):
        self.root        = root
        self.root.title("Chain Reaction")
        self.root.configure(bg="#0D0D1A")
        self.root.resizable(True, True)

        # ── Compute responsive layout ──────────────────────────
        L = compute_layout(root)
        self.CS  = L["CELL_SIZE"]   # cell size
        self.PAD = L["PADDING"]
        self.W   = L["W"]
        self.H   = L["H"]
        self.L   = L               # keep full dict for font sizes

        self.num_players   = num_players
        self.my_index      = my_index
        self.net           = net
        self.opponent_name = opponent_name

        self.board       = [[0]*COLS for _ in range(ROWS)]
        self.owner       = [[-1]*COLS for _ in range(ROWS)]
        self.active      = [True] * num_players
        self.turn        = 0
        self.move_count  = 0
        self.animating   = False
        self.orb_items   = {}
        self._pulse_beat = 0.0
        self._running    = True
        self._history    = []

        self._build_ui()
        self._draw_grid()
        self._update_status()
        self._pulse_loop()
        if self.net:
            self._poll_network()

    # ── Snapshot ──────────────────────────────────────────────
    def _snapshot(self):
        self._history.append((
            copy.deepcopy(self.board),
            copy.deepcopy(self.owner),
            copy.deepcopy(self.active),
            self.turn,
            self.move_count,
        ))
        self._undo_btn.config(state=tk.NORMAL)

    # ── UI ────────────────────────────────────────────────────
    def _build_ui(self):
        L = self.L
        hdr = tk.Frame(self.root, bg="#0D0D1A")
        hdr.pack(pady=(10, 2))
        tk.Label(hdr, text="CHAIN REACTION",
                 font=tkfont.Font(family=FONT_FAMILY, size=L["FS_TITLE"], weight="bold"),
                 fg="#E0E0FF", bg="#0D0D1A").pack()

        self._net_var = tk.StringVar()
        self._net_lbl = tk.Label(self.root, textvariable=self._net_var,
                                 font=tkfont.Font(family=FONT_FAMILY, size=L["FS_NET"]),
                                 fg="#44FF88", bg="#0D0D1A")
        self._net_lbl.pack()
        if self.net:
            role = "Host" if self.my_index == 0 else "Guest"
            self._net_var.set(
                f"[LAN {role}]  You = {PLAYERS[self.my_index][0]}"
                f"  |  Opponent = {self.opponent_name}")
        else:
            self._net_var.set("Local multiplayer")

        outer = tk.Frame(self.root, bg="#3A3AFF", padx=2, pady=2)
        outer.pack(padx=10)
        inner = tk.Frame(outer, bg="#1A1A2E", padx=1, pady=1)
        inner.pack()

        self.canvas = tk.Canvas(inner, width=self.W, height=self.H,
                                bg="#0A0A18", highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_click)

        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(self.root, textvariable=self.status_var,
                                   font=tkfont.Font(family=FONT_FAMILY,
                                                    size=L["FS_STATUS"], weight="bold"),
                                   fg="#FFFFFF", bg="#0D0D1A", pady=4)
        self.status_lbl.pack()

        self.score_frame = tk.Frame(self.root, bg="#0D0D1A")
        self.score_frame.pack(pady=(0, 4))
        self.score_vars = []
        for i in range(self.num_players):
            sv = tk.StringVar()
            tk.Label(self.score_frame, textvariable=sv,
                     font=tkfont.Font(family=FONT_FAMILY, size=L["FS_SCORE"]),
                     fg=PLAYERS[i][1], bg="#0D0D1A", padx=8).pack(side=tk.LEFT)
            self.score_vars.append(sv)

        btn_frame = tk.Frame(self.root, bg="#0D0D1A")
        btn_frame.pack(pady=(0, 8))
        bf = tkfont.Font(family=FONT_FAMILY, size=L["FS_BTN"], weight="bold")

        self._undo_btn = tk.Button(btn_frame, text="UNDO", font=bf,
                  fg="#0D0D1A", bg="#888800", activebackground="#BBBB00",
                  disabledforeground="#444433",
                  bd=0, padx=10, pady=3, cursor="hand2",
                  state=tk.DISABLED, command=self._undo)
        self._undo_btn.pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="RESTART", font=bf,
                  fg="#0D0D1A", bg="#5050FF", activebackground="#7070FF",
                  bd=0, padx=10, pady=3, cursor="hand2",
                  command=self._restart).pack(side=tk.LEFT, padx=5)

    # ── Grid ──────────────────────────────────────────────────
    def _draw_grid(self):
        CS, PAD = self.CS, self.PAD
        self.canvas.delete("grid")
        for r in range(ROWS):
            for c in range(COLS):
                x1 = PAD + c * CS
                y1 = PAD + r * CS
                x2, y2 = x1+CS, y1+CS
                shade = "#111128" if (r+c)%2==0 else "#0E0E22"
                self.canvas.create_rectangle(x1, y1, x2, y2,
                    fill=shade, outline="#2A2A5A", width=1, tags="grid")
                cm = critical_mass(r, c)
                dot_r  = max(2, CS // 28)
                spacing = max(6, CS // 10)
                dots_x = x1 + CS//2 - (cm-1)*spacing//2
                for d in range(cm):
                    dx = dots_x + d*spacing
                    dy = y2 - max(6, CS//12)
                    self.canvas.create_oval(dx-dot_r, dy-dot_r, dx+dot_r, dy+dot_r,
                        fill="#2A2A6A", outline="", tags="grid")

    # ── Cell helpers ──────────────────────────────────────────
    def _cell_center(self, r, c):
        return (self.PAD + c*self.CS + self.CS//2,
                self.PAD + r*self.CS + self.CS//2)

    def _render_cell(self, r, c):
        for orb in self.orb_items.pop((r, c), []):
            orb.delete()
        n = self.board[r][c]
        if n == 0:
            return
        p    = self.owner[r][c]
        fill = PLAYERS[p][1]
        glow = PLAYERS[p][3]
        cx, cy = self._cell_center(r, c)
        d = max(8, self.CS // 5)
        orb_r = max(6, self.CS // 6)
        offset_map = {
            1: [(0,0)],
            2: [(-d//2,0),(d//2,0)],
            3: [(0,-d//2),(-d//2,d//2),(d//2,d//2)],
            4: [(-d//2,-d//2),(d//2,-d//2),(-d//2,d//2),(d//2,d//2)],
        }
        orbs = []
        for ox, oy in offset_map.get(min(n, 4), [(0,0)]):
            tag = f"orb_{r}_{c}"
            orbs.append(Orb(self.canvas, cx+ox, cy+oy, orb_r, fill, glow, tag))
        self.orb_items[(r, c)] = orbs

    def _render_all(self):
        for r in range(ROWS):
            for c in range(COLS):
                self._render_cell(r, c)

    # ── Click ─────────────────────────────────────────────────
    def _on_click(self, event):
        if self.animating:
            return
        if self.net and self.turn != self.my_index:
            self._flash_msg("Wait for your turn!")
            return
        c = (event.x - self.PAD) // self.CS
        r = (event.y - self.PAD) // self.CS
        if not (0 <= r < ROWS and 0 <= c < COLS):
            return
        p = self.turn
        if self.board[r][c] > 0 and self.owner[r][c] != p:
            cx, cy = self._cell_center(r, c)
            rad = self.CS // 2 - 2
            iid = self.canvas.create_oval(cx-rad, cy-rad, cx+rad, cy+rad,
                fill="", outline="#FF0000", width=3)
            self.root.after(300, lambda: self.canvas.delete(iid))
            return
        self._snapshot()
        if self.net:
            self.net.send({"type": "move", "r": r, "c": c, "player": p})
        self._place(r, c, p)

    def _flash_msg(self, text):
        iid = self.canvas.create_text(self.W//2, self.H//2, text=text,
            fill="#FFD700",
            font=tkfont.Font(family=FONT_FAMILY, size=self.L["FS_FLASH"], weight="bold"))
        self.root.after(900, lambda: self.canvas.delete(iid))

    # ── Game logic ────────────────────────────────────────────
    def _place(self, r, c, player):
        self.move_count += 1
        self.board[r][c] += 1
        self.owner[r][c]  = player
        self._render_cell(r, c)
        self.animating = True
        self._explode_queue = deque()
        if self.board[r][c] >= critical_mass(r, c):
            self._explode_queue.append((r, c))
        self._process_explosions()

    def _process_explosions(self):
        if not self._explode_queue:
            self.animating = False
            self._next_turn()
            return
        r, c = self._explode_queue.popleft()
        if self.board[r][c] < critical_mass(r, c):
            self._process_explosions()
            return
        self._animate_explosion(r, c, callback=self._after_explosion)

    def _after_explosion(self, r, c):
        p = self.owner[r][c]
        self.board[r][c] -= critical_mass(r, c)
        if self.board[r][c] == 0:
            self.owner[r][c] = -1
        self._render_cell(r, c)
        for nr, nc in neighbours(r, c):
            self.board[nr][nc] += 1
            self.owner[nr][nc]  = p
            self._render_cell(nr, nc)
            if self.board[nr][nc] >= critical_mass(nr, nc):
                self._explode_queue.append((nr, nc))
        self._check_elimination()
        if self._check_winner():
            return
        self.root.after(ANIM_DELAY, self._process_explosions)

    def _check_elimination(self):
        if self.move_count <= self.num_players:
            return
        for p in range(self.num_players):
            if not self.active[p]:
                continue
            if not any(self.owner[r][c] == p
                       for r in range(ROWS) for c in range(COLS)):
                self.active[p] = False

    def _check_winner(self):
        alive = [p for p in range(self.num_players) if self.active[p]]
        if len(alive) == 1:
            self._show_winner(alive[0])
            return True
        return False

    def _next_turn(self):
        self.turn = (self.turn+1) % self.num_players
        while not self.active[self.turn]:
            self.turn = (self.turn+1) % self.num_players
        self._update_status()

    # ── Undo ──────────────────────────────────────────────────
    def _undo(self):
        if self.animating or not self._history:
            return
        if self.net and self.turn != self.my_index:
            self._flash_msg("Can't undo opponent's move!")
            return
        board, owner, active, turn, move_count = self._history.pop()
        self.board      = board
        self.owner      = owner
        self.active     = active
        self.turn       = turn
        self.move_count = move_count
        for orbs in self.orb_items.values():
            for orb in orbs:
                orb.delete()
        self.orb_items = {}
        self._render_all()
        self._update_status()
        flash = self.canvas.create_rectangle(0, 0, self.W, self.H,
            fill="#FFFF88", outline="", stipple="gray25")
        self.root.after(200, lambda: self.canvas.delete(flash))
        if not self._history:
            self._undo_btn.config(state=tk.DISABLED)

    # ── Explosion animation ───────────────────────────────────
    def _animate_explosion(self, r, c, callback):
        cx, cy = self._cell_center(r, c)
        color  = PLAYERS[self.owner[r][c]][1]
        rad    = int(self.CS * 0.44)
        ring   = self.canvas.create_oval(cx-rad, cy-rad, cx+rad, cy+rad,
                    fill="", outline=color, width=4)
        parts  = []
        for nr, nc in neighbours(r, c):
            nx, ny = self._cell_center(nr, nc)
            angle  = math.atan2(ny-cy, nx-cx)
            p_rad  = max(4, self.CS//16)
            for spread in (-0.3, 0, 0.3):
                pid = self.canvas.create_oval(cx-p_rad, cy-p_rad, cx+p_rad, cy+p_rad,
                        fill=color, outline="white", width=1)
                parts.append((pid, cx, cy, angle+spread, nx, ny, p_rad))
        sparks = []
        spk_len = max(6, self.CS // 12)
        for _ in range(12):
            ang = random.uniform(0, 2*math.pi)
            spk = self.canvas.create_line(cx, cy,
                    cx+spk_len*math.cos(ang), cy+spk_len*math.sin(ang),
                    fill=color, width=2)
            sparks.append((spk, ang))
        self._run_explosion_frames(r, c, ring, parts, sparks, 0, callback, rad)

    def _run_explosion_frames(self, r, c, ring, parts, sparks, frame, callback, base_rad):
        total = 10
        if frame > total:
            self.canvas.delete(ring)
            for pid, *_ in parts: self.canvas.delete(pid)
            for spk, _ in sparks: self.canvas.delete(spk)
            callback(r, c)
            return
        t      = frame / total
        cx, cy = self._cell_center(r, c)
        size   = base_rad + base_rad * 0.7 * t
        self.canvas.coords(ring, cx-size, cy-size, cx+size, cy+size)
        self.canvas.itemconfig(ring, width=max(1, int(4*(1-t))))
        for pid, sx, sy, angle, tx, ty, pr in parts:
            self.canvas.coords(pid,
                sx+(tx-sx)*t-pr, sy+(ty-sy)*t-pr,
                sx+(tx-sx)*t+pr, sy+(ty-sy)*t+pr)
        for spk, ang in sparks:
            l = (max(6, self.CS//12)) + int(self.CS * 0.35 * t)
            self.canvas.coords(spk, cx, cy,
                cx+l*math.cos(ang), cy+l*math.sin(ang))
        self.root.after(ANIM_DELAY,
            lambda: self._run_explosion_frames(
                r, c, ring, parts, sparks, frame+1, callback, base_rad))

    # ── Pulse ─────────────────────────────────────────────────
    def _pulse_loop(self):
        if not self._running:
            return
        try:
            self._pulse_beat = (self._pulse_beat + 0.08) % (2*math.pi)
            beat = (math.sin(self._pulse_beat) + 1) / 2
            for (r, c), orbs in list(self.orb_items.items()):
                if self.owner[r][c] == self.turn:
                    for orb in orbs:
                        orb.pulse(beat)
        except tk.TclError:
            self._running = False
            return
        self.root.after(PULSE_MS, self._pulse_loop)

    # ── Status ────────────────────────────────────────────────
    def _update_status(self):
        p = self.turn
        name, color = PLAYERS[p][0], PLAYERS[p][1]
        self.status_lbl.config(fg=color)
        if self.net:
            if p == self.my_index:
                self.status_var.set(f"YOUR Turn  ({name})")
            else:
                self.status_var.set(f"Waiting for opponent...  ({name})")
        else:
            self.status_var.set(f"{name}'s Turn")
        for i in range(self.num_players):
            if self.active[i]:
                cnt = sum(self.board[r][c]
                          for r in range(ROWS) for c in range(COLS)
                          if self.owner[r][c] == i)
                self.score_vars[i].set(f"{PLAYERS[i][0]}: {cnt}")
            else:
                self.score_vars[i].set(f"[OUT] {PLAYERS[i][0]}")

    # ── Winner ────────────────────────────────────────────────
    def _show_winner(self, p):
        self.animating = True
        self._history.clear()
        self._undo_btn.config(state=tk.DISABLED)
        name, color = PLAYERS[p][0], PLAYERS[p][1]
        self.status_var.set(f"{name} WINS!")
        self.status_lbl.config(fg=color)
        self.canvas.create_rectangle(0, 0, self.W, self.H,
            fill="#000000", stipple="gray50", tags="overlay")
        self.canvas.create_text(self.W//2, self.H//2+10,
            text=f"{name} Wins!",
            font=tkfont.Font(family=FONT_FAMILY, size=self.L["FS_WIN"], weight="bold"),
            fill=color, tags="overlay")
        self._fireworks_loop(20)

    def _fireworks_loop(self, count):
        if count <= 0:
            self._countdown_to_menu(3)
            return
        cx    = random.randint(50, max(51, self.W-50))
        cy    = random.randint(50, max(51, self.H//2))
        color = random.choice([p[1] for p in PLAYERS])
        ids   = []
        for _ in range(16):
            ang = random.uniform(0, 2*math.pi)
            ln  = self.canvas.create_line(cx, cy,
                    cx+20*math.cos(ang), cy+20*math.sin(ang),
                    fill=color, width=2, tags="overlay")
            ids.append(ln)
        self.root.after(300, lambda: [self.canvas.delete(i) for i in ids])
        self.root.after(200, lambda: self._fireworks_loop(count-1))

    def _extra_fireworks(self, count):
        if count <= 0:
            return
        cx    = random.randint(50, max(51, self.W-50))
        cy    = random.randint(50, max(51, self.H//2))
        color = random.choice([p[1] for p in PLAYERS])
        ids   = []
        for _ in range(16):
            ang = random.uniform(0, 2*math.pi)
            ln  = self.canvas.create_line(cx, cy,
                    cx+20*math.cos(ang), cy+20*math.sin(ang),
                    fill=color, width=2, tags="overlay")
            ids.append(ln)
        self.root.after(300, lambda: [self.canvas.delete(i) for i in ids])
        self.root.after(200, lambda: self._extra_fireworks(count-1))

    def _countdown_to_menu(self, secs):
        self.canvas.delete("countdown")
        self.canvas.create_text(self.W//2, self.H//2+int(self.H*0.12),
            text=f"Returning to menu in {secs}...",
            font=tkfont.Font(family=FONT_FAMILY, size=self.L["FS_CDOWN"]),
            fill="#AAAACC", tags=("overlay", "countdown"))
        if secs > 0:
            self._extra_fireworks(4)
            self.root.after(1000, lambda: self._countdown_to_menu(secs-1))
        else:
            self.root.after(600, self._go_to_menu)

    def _go_to_menu(self):
        self._running = False
        if self.net:
            self.net.close()
        for w in self.root.winfo_children():
            w.destroy()
        StartScreen(self.root)

    def _restart(self):
        self._running = False
        if self.net:
            self.net.send({"type": "restart"})
        self.board      = [[0]*COLS for _ in range(ROWS)]
        self.owner      = [[-1]*COLS for _ in range(ROWS)]
        self.active     = [True] * self.num_players
        self.turn       = 0
        self.move_count = 0
        self.animating  = False
        self.orb_items  = {}
        self._history.clear()
        self._undo_btn.config(state=tk.DISABLED)
        self.canvas.delete("all")
        self._draw_grid()
        self._update_status()
        self._running = True
        self._pulse_loop()

    # ── Network polling ───────────────────────────────────────
    def _poll_network(self):
        if not self._running:
            return
        try:
            while not self.net.recv_queue.empty():
                msg = self.net.recv_queue.get_nowait()
                self._handle_net_msg(msg)
        except:
            pass
        self.root.after(50, self._poll_network)

    def _handle_net_msg(self, msg):
        t = msg.get("type")
        if t == "move":
            r, c, player = msg["r"], msg["c"], msg["player"]
            if not self.animating:
                self._place(r, c, player)
        elif t == "restart":
            self._restart()
        elif t == "disconnected":
            self._net_var.set("Opponent disconnected!")
            messagebox.showwarning("Disconnected",
                "Your opponent has disconnected.")


# ── Start Screen ──────────────────────────────────────────────
class StartScreen:
    def __init__(self, root):
        self.root = root
        root.title("Chain Reaction - Setup")
        root.configure(bg="#0D0D1A")
        root.resizable(False, False)

        # Use a small temp window to query screen size for font scaling
        sw = root.winfo_screenwidth()
        scale = max(0.6, min(1.0, sw / 1280))
        def fs(b): return max(7, int(b * scale))

        tk.Label(root, text="CHAIN REACTION",
                 font=tkfont.Font(family=FONT_FAMILY, size=fs(22), weight="bold"),
                 fg="#A0A0FF", bg="#0D0D1A").pack(pady=(30, 6))

        sf = tkfont.Font(family=FONT_FAMILY, size=fs(11))
        tk.Label(root, text="Choose how to play",
                 font=sf, fg="#888899", bg="#0D0D1A").pack(pady=(0, 16))

        bf = tkfont.Font(family=FONT_FAMILY, size=fs(13), weight="bold")

        tk.Label(root, text="-- Local --", font=sf, fg="#555577", bg="#0D0D1A").pack()
        for n in range(2, 5):
            tk.Button(root, text=f"{n} Players",
                font=bf, fg="#0D0D1A", bg=PLAYERS[n-2][1],
                activebackground=PLAYERS[n-2][2],
                bd=0, padx=18, pady=7, cursor="hand2",
                command=lambda x=n: self._start_local(x)).pack(pady=3, ipadx=8)

        tk.Label(root, text="-- LAN (2 players) --",
                 font=sf, fg="#555577", bg="#0D0D1A").pack(pady=(14, 3))

        bf2 = tkfont.Font(family=FONT_FAMILY, size=fs(12), weight="bold")
        tk.Button(root, text="Host Game",
            font=bf2, fg="#0D0D1A", bg="#00BBDD", activebackground="#00DDFF",
            bd=0, padx=18, pady=7, cursor="hand2",
            command=self._host).pack(pady=3, ipadx=8)

        tk.Button(root, text="Join Game",
            font=bf2, fg="#0D0D1A", bg="#BB44FF", activebackground="#DD66FF",
            bd=0, padx=18, pady=7, cursor="hand2",
            command=self._join).pack(pady=3, ipadx=8)

        tk.Label(root, text="", bg="#0D0D1A").pack(pady=6)

        self._wf_size  = fs(12)
        self._ip_size  = fs(18)

    def _start_local(self, n):
        for w in self.root.winfo_children(): w.destroy()
        ChainReaction(self.root, num_players=n)

    def _host(self):
        net = NetworkManager()
        ip  = get_local_ip()

        wait_win = tk.Toplevel(self.root)
        wait_win.title("Waiting for opponent...")
        wait_win.configure(bg="#0D0D1A")
        wait_win.resizable(False, False)
        wf = tkfont.Font(family=FONT_FAMILY, size=self._wf_size)
        tk.Label(wait_win, text="Share your IP with the other player:",
                 font=wf, fg="#AAAACC", bg="#0D0D1A").pack(padx=30, pady=(20, 6))
        tk.Label(wait_win, text=ip,
                 font=tkfont.Font(family=FONT_FAMILY, size=self._ip_size, weight="bold"),
                 fg="#00FF88", bg="#0D0D1A").pack(padx=30, pady=(0, 6))
        port_var = tk.StringVar(value=f"Port: {PORT}  (binding...)")
        tk.Label(wait_win, textvariable=port_var,
                 font=wf, fg="#888899", bg="#0D0D1A").pack()
        tk.Label(wait_win, text="Waiting for opponent to connect...",
                 font=wf, fg="#FFAA00", bg="#0D0D1A").pack(pady=(10, 20))
        tk.Button(wait_win, text="Cancel", font=wf,
                  fg="#0D0D1A", bg="#FF4757", bd=0, padx=12, pady=4,
                  command=lambda: [net.close(), wait_win.destroy()]).pack(pady=(0, 16))

        def on_connected(addr):
            self.root.after(0, lambda: self._launch_game(
                net, my_index=0, opponent_name=f"Guest ({addr})",
                cleanup=wait_win.destroy))

        def on_bind_fail(err):
            self.root.after(0, lambda: [
                wait_win.destroy(),
                messagebox.showerror("Cannot Host",
                    f"{err}\n\nFix: open a terminal and run:\n  fuser -k {PORT}/tcp")
            ])

        net.start_server(on_connected_cb=on_connected, on_fail_cb=on_bind_fail)

        def update_port_label():
            p = getattr(net, '_bound_port', None)
            if p:
                port_var.set(f"Port: {p}")
        self.root.after(300, update_port_label)

    def _join(self):
        ip = simpledialog.askstring("Join Game",
            "Enter the host's IP address:", parent=self.root)
        if not ip:
            return
        ip  = ip.strip()
        net = NetworkManager()

        conn_win = tk.Toplevel(self.root)
        conn_win.title("Connecting...")
        conn_win.configure(bg="#0D0D1A")
        conn_win.resizable(False, False)
        wf = tkfont.Font(family=FONT_FAMILY, size=self._wf_size)
        tk.Label(conn_win, text=f"Connecting to {ip}:{PORT}...",
                 font=wf, fg="#FFAA00", bg="#0D0D1A").pack(padx=30, pady=30)

        def on_connected(addr):
            self.root.after(0, lambda: self._launch_game(
                net, my_index=1, opponent_name=f"Host ({addr})",
                cleanup=conn_win.destroy))

        def on_fail(err):
            self.root.after(0, lambda: [
                conn_win.destroy(),
                messagebox.showerror("Connection Failed",
                    f"Could not connect to {ip}:\n{err}")
            ])

        net.connect_to(ip, on_connected_cb=on_connected, on_fail_cb=on_fail)

    def _launch_game(self, net, my_index, opponent_name, cleanup=None):
        if cleanup:
            try: cleanup()
            except: pass
        for w in self.root.winfo_children():
            w.destroy()
        ChainReaction(self.root, num_players=2,
                      my_index=my_index, net=net,
                      opponent_name=opponent_name)


# ── Entry ─────────────────────────────────────────────────────
if __name__ == "__main__":
    root = tk.Tk()
    StartScreen(root)
    root.mainloop()
