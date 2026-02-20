# ==================================================================================
# 🐦 HARPIA QUANTUM LABS - ANIMATED TORUS PLAYER
# 💎 Edition: V24.3 - FULL PARQUET READER + QUANTUM TUNNELING VISUALIZER
# ----------------------------------------------------------------------------------
# Reads:  telemetria_v21_cirq_diamond.parquet  OR  telemetria_v22_cirq_tunnel.parquet
# Renders: Animated 3D torus with trails, HUD, singularity flash, quantum leap effect
#
# IMPROVEMENTS over V24.2:
#   - Auto-detects V22 tunneling columns (q{i}_tp, q{i}_tx/ty/tz)
#   - 4 VIEW MODES: BASE / GLITCH / TUNNEL / COHERENCE MAP
#   - Quantum Leap flash: when tunnel count spikes → screen burst + qubit halos
#   - Singularity nodes: red ring + enlarged point (from fibonacci_ai if available)
#   - Live HUD: coherence meter, VR suppression bar, tunneling current, noise RMS
#   - Glitch trail mode: trails colored by Glitch_Envelope intensity
#   - Keyboard controls: SPACE=pause, M=mode, ←/→=seek, +/-=speed
#   - Color scheme: deep space black, diamond cyan, phoenix gold, tunnel orange
# ==================================================================================

import matplotlib
try:
    matplotlib.use('Qt5Agg')
except Exception:
    try:
        matplotlib.use('TkAgg')
    except Exception:
        matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from matplotlib.animation import FuncAnimation
from matplotlib.colors import LinearSegmentedColormap
from mpl_toolkits.mplot3d import Axes3D
import pandas as pd
import numpy as np
import sys, os, warnings, time

warnings.filterwarnings("ignore")

# ──────────────────────────────────────────────────
# OPTIONAL: Fibonacci AI (silent, no terminal noise)
# ──────────────────────────────────────────────────
try:
    from fibonacci_ai import SPHY_Driver
    _driver_ia = SPHY_Driver()
    _driver_ia.sincronizar_campo()
    _HAS_IA = True
except ImportError:
    _driver_ia = None
    _HAS_IA = False

def _detect_singularities_silent(slice_data, n_nodes):
    """Run fibonacci_ai singularity detection with stdout suppressed."""
    if not _HAS_IA:
        return []
    sys.stdout = open(os.devnull, 'w')
    try:
        result = _driver_ia.detectar_singularidade(slice_data, n_nodes)
    except Exception:
        result = []
    finally:
        sys.stdout = sys.__stdout__
    return result


# ──────────────────────────────────────────────────
# COLOR PALETTES
# ──────────────────────────────────────────────────
C_BG        = '#020408'
C_TORUS     = '#00FFFF'
C_TORUS2    = '#004466'
C_GOLD      = '#FFD700'
C_WHITE     = '#F0F8FF'
C_SINGULARITY = '#FF0055'
C_TUNNEL    = '#FF6B00'
C_TUNNEL_HL = '#FFB347'
C_CLASSICAL = '#00FF88'
C_GLITCH    = '#FF1050'
C_VR        = '#9B30FF'
C_NOISE     = '#FF3060'
C_DIM       = '#1a3a4a'

# Custom colormaps
_cmap_cool_hot = LinearSegmentedColormap.from_list(
    'cool_hot', ['#0044ff', '#00f5ff', '#ffffff', '#ffd700', '#ff6b00'], N=256)
_cmap_coherence = LinearSegmentedColormap.from_list(
    'coherence', ['#ff1050', '#ff6b00', '#ffd700', '#00f5ff', '#ffffff'], N=256)


# ──────────────────────────────────────────────────
# GLOBAL PLAYER STATE
# ──────────────────────────────────────────────────
class PlayerState:
    def __init__(self):
        self.playing       = True
        self.speed         = 1.0
        self.frame         = 0
        self.mode          = 'base'        # 'base' | 'glitch' | 'tunnel' | 'coherence'
        self.lookback      = 18
        self.tunnel_thresh = 0.25
        self.leap_frame    = -999          # frame where last leap triggered
        self.leap_cooldown = 60            # frames between leaps
        self.prev_tunnel_count = 0
        self.mode_labels   = ['base', 'glitch', 'tunnel', 'coherence']
        self.mode_idx      = 0

    def toggle_play(self):
        self.playing = not self.playing

    def next_mode(self):
        self.mode_idx = (self.mode_idx + 1) % len(self.mode_labels)
        self.mode = self.mode_labels[self.mode_idx]


# ──────────────────────────────────────────────────
# MAIN PLAYER
# ──────────────────────────────────────────────────
def player_harpia_v24(file_path=None):
    # ── File selection ──
    candidates = [
        'telemetria_v22_cirq_tunnel.parquet',
        'telemetria_v21_cirq_diamond.parquet',
        'telemetria_v21_cirq_diamond.csv',
    ]
    if file_path is None:
        for c in candidates:
            if os.path.exists(c):
                file_path = c
                break
    if file_path is None or not os.path.exists(file_path):
        print("❌  No parquet/csv found. Pass file_path= or place in working directory.")
        print(f"    Looked for: {candidates}")
        return

    print(f"📂  Loading: {file_path}")
    t0 = time.perf_counter()
    df = pd.read_parquet(file_path) if file_path.endswith('.parquet') else pd.read_csv(file_path)
    print(f"✅  Loaded {len(df):,} frames × {len(df.columns):,} cols in {time.perf_counter()-t0:.2f}s")

    # ── Detect columns ──
    x_cols  = sorted([c for c in df.columns if c.endswith('_x') and c.startswith('q')])
    n_q     = len(x_cols)
    total_f = len(df)

    has_glitch  = 'q0_gx' in df.columns
    has_tunnel  = 'q0_tp'  in df.columns
    has_env     = 'Glitch_Envelope' in df.columns
    has_noise   = 'Noise_RMS'       in df.columns
    has_vr      = 'VRGain_mean'     in df.columns
    has_twkb    = 'Tunnel_Prob_mean' in df.columns
    has_coher   = 'q0_S'            in df.columns

    print(f"   Qubits    : {n_q}")
    print(f"   Glitch    : {'✅' if has_glitch else '—'}")
    print(f"   Tunneling : {'✅' if has_tunnel else '—'}")
    print(f"   VR SPHY   : {'✅' if has_vr else '—'}")

    # Torus geometry params (from parquet scale)
    R_TOR, r_TOR, F_FLAT = 21.0, 2.5, 0.000001

    # Pre-extract numpy arrays for speed
    X  = df[[f'q{i}_x' for i in range(n_q)]].values.astype(np.float32)
    Y  = df[[f'q{i}_y' for i in range(n_q)]].values.astype(np.float32)
    Z  = df[[f'q{i}_z' for i in range(n_q)]].values.astype(np.float32)

    GX = df[[f'q{i}_gx' for i in range(n_q)]].values.astype(np.float32) if has_glitch else X.copy()
    GY = df[[f'q{i}_gy' for i in range(n_q)]].values.astype(np.float32) if has_glitch else Y.copy()
    GZ = df[[f'q{i}_gz' for i in range(n_q)]].values.astype(np.float32) if has_glitch else Z.copy()

    TX = df[[f'q{i}_tx' for i in range(n_q)]].values.astype(np.float32) if has_tunnel else X.copy()
    TY = df[[f'q{i}_ty' for i in range(n_q)]].values.astype(np.float32) if has_tunnel else Y.copy()
    TZ = df[[f'q{i}_tz' for i in range(n_q)]].values.astype(np.float32) if has_tunnel else Z.copy()

    TP = df[[f'q{i}_tp' for i in range(n_q)]].values.astype(np.float32) if has_tunnel else np.zeros((total_f, n_q), dtype=np.float32)
    SQ = df[[f'q{i}_S'  for i in range(n_q)]].values.astype(np.float32) if has_coher  else np.ones( (total_f, n_q), dtype=np.float32)

    ENV   = df['Glitch_Envelope'].values  if has_env   else np.zeros(total_f)
    NR    = df['Noise_RMS'].values        if has_noise  else np.zeros(total_f)
    VRG   = df['VRGain_mean'].values      if has_vr     else np.zeros(total_f)
    TWKB  = df['Tunnel_Prob_mean'].values if has_twkb   else np.zeros(total_f)
    TCNT  = df['Tunnel_Count'].values     if 'Tunnel_Count' in df.columns else np.zeros(total_f)
    BCNT  = df['Burst_Count'].values      if 'Burst_Count'  in df.columns else np.zeros(total_f)

    state = PlayerState()

    # ── Figure layout ──
    fig = plt.figure(figsize=(18, 11), facecolor=C_BG)
    fig.patch.set_facecolor(C_BG)

    gs = gridspec.GridSpec(
        4, 5,
        figure=fig,
        left=0.01, right=0.99,
        top=0.96,  bottom=0.03,
        wspace=0.15, hspace=0.35
    )

    # Main 3D axis (large, center)
    ax3d = fig.add_subplot(gs[0:3, 1:4], projection='3d')
    ax3d.set_facecolor(C_BG)
    ax3d.axis('off')
    ax3d.set_box_aspect([1, 1, 0.25])

    # Side panels
    ax_coh   = fig.add_subplot(gs[0, 0])    # coherence meter
    ax_vr    = fig.add_subplot(gs[1, 0])    # VR/noise
    ax_mode  = fig.add_subplot(gs[2, 0])    # mode info
    ax_tun   = fig.add_subplot(gs[0, 4])    # tunneling
    ax_burst = fig.add_subplot(gs[1, 4])    # burst / glitch
    ax_log   = fig.add_subplot(gs[2, 4])    # event log

    # Bottom waveforms
    ax_wave_n = fig.add_subplot(gs[3, 0:2])   # noise wave
    ax_wave_t = fig.add_subplot(gs[3, 2:4])   # tunnel wave
    ax_wave_c = fig.add_subplot(gs[3, 4])     # coherence wave

    for ax in [ax_coh, ax_vr, ax_mode, ax_tun, ax_burst, ax_log,
               ax_wave_n, ax_wave_t, ax_wave_c]:
        ax.set_facecolor(C_BG)
        for sp in ax.spines.values():
            sp.set_edgecolor(C_DIM)
        ax.tick_params(colors='#2a5a6a', labelsize=7)

    # ── Static torus wireframe ──
    u_t, v_t = np.mgrid[0:2*np.pi:80j, 0:2*np.pi:40j]
    xt = (R_TOR + r_TOR * np.cos(v_t)) * np.cos(u_t)
    yt = (R_TOR + r_TOR * np.cos(v_t)) * np.sin(u_t)
    zt = (r_TOR * F_FLAT) * np.sin(v_t)
    ax3d.plot_wireframe(xt, yt, zt, color=C_TORUS2, alpha=0.08, linewidth=0.3, zorder=0)

    # ── Scatter plots (updated each frame) ──
    ms = 3 if n_q > 200 else (5 if n_q > 50 else 8)

    # Trails (lines per qubit — updated as LineCollections for speed)
    # We draw one scatter + point per qubit each frame
    scat_points = ax3d.scatter([], [], [], s=ms**2, c='w', zorder=5, depthshade=True)

    # Trail lines (limit: we draw 1 aggregated polyline per qubit via set_data)
    # For performance: only draw subset of qubits for trails
    trail_stride  = max(1, n_q // 60)   # show trails for at most 60 qubits
    trail_lines   = [ax3d.plot([], [], [], lw=0.8, alpha=0.4)[0]
                     for _ in range(0, n_q, trail_stride)]

    # Leap halo (drawn as scatter, hidden unless leap)
    halo_scat = ax3d.scatter([], [], [], s=200, c=C_TUNNEL, alpha=0.0, edgecolors=C_TUNNEL_HL, zorder=6)

    # ── HUD text ──
    title_txt = fig.text(0.5, 0.975,
        '⚛  HARPIA V24.3  —  QUANTUM TORUS PLAYER',
        ha='center', va='top', color=C_TORUS,
        fontsize=13, fontfamily='monospace', fontweight='bold')

    subtitle_txt = fig.text(0.5, 0.955,
        '', ha='center', va='top', color='#005566',
        fontsize=8, fontfamily='monospace')

    status_txt = ax3d.text2D(0.02, 0.97, '', transform=ax3d.transAxes,
        color=C_WHITE, fontsize=10, fontfamily='monospace', fontweight='bold',
        verticalalignment='top')

    frame_txt = ax3d.text2D(0.98, 0.97, '', transform=ax3d.transAxes,
        color=C_GOLD, fontsize=9, fontfamily='monospace', fontweight='bold',
        ha='right', va='top')

    # ── Side panel artists ──
    # Coherence meter (horizontal bar)
    ax_coh.set_xlim(0, 1); ax_coh.set_ylim(0, 1)
    ax_coh.set_title('COHERENCE', color=C_TORUS, fontsize=7, pad=3, fontfamily='monospace')
    coh_bg   = ax_coh.barh(0.5, 1.0, height=0.3, color=C_DIM, align='center')
    coh_bar, = ax_coh.barh(0.5, 0.0, height=0.3, color=C_TORUS, align='center')
    coh_val  = ax_coh.text(0.5, 0.78, '99.984%', ha='center', color=C_TORUS,
                            fontsize=10, fontfamily='monospace', fontweight='bold')
    coh_min_t = ax_coh.text(0.02, 0.08, 'MIN', ha='left', color='#ff3060', fontsize=6, fontfamily='monospace')
    coh_max_t = ax_coh.text(0.98, 0.08, 'MAX', ha='right', color=C_GOLD, fontsize=6, fontfamily='monospace')
    ax_coh.set_xticks([]); ax_coh.set_yticks([])

    # VR / noise
    ax_vr.set_xlim(0, 1); ax_vr.set_ylim(0, 1)
    ax_vr.set_title('VR SPHY  |  NOISE', color=C_VR, fontsize=7, pad=3, fontfamily='monospace')
    vr_bg    = ax_vr.barh(0.72, 1.0, height=0.22, color=C_DIM, align='center')
    vr_bar,  = ax_vr.barh(0.72, 0.0, height=0.22, color=C_VR,  align='center')
    vr_val   = ax_vr.text(0.5, 0.88, 'VR 0.0%', ha='center', color=C_VR,
                           fontsize=8, fontfamily='monospace', fontweight='bold')
    noise_bg = ax_vr.barh(0.28, 1.0, height=0.22, color=C_DIM, align='center')
    noise_bar, = ax_vr.barh(0.28, 0.0, height=0.22, color=C_NOISE, align='center')
    noise_val = ax_vr.text(0.5, 0.12, 'NOISE 0.000', ha='center', color=C_NOISE,
                            fontsize=8, fontfamily='monospace', fontweight='bold')
    ax_vr.set_xticks([]); ax_vr.set_yticks([])

    # Mode info
    ax_mode.set_xlim(0, 1); ax_mode.set_ylim(0, 1)
    ax_mode.set_title('VIEW MODE', color='#2a5a6a', fontsize=7, pad=3, fontfamily='monospace')
    mode_val = ax_mode.text(0.5, 0.62, 'BASE', ha='center', color=C_GOLD,
                             fontsize=14, fontfamily='monospace', fontweight='bold')
    mode_hint = ax_mode.text(0.5, 0.25,
        'M=mode  SPC=pause\n←/→=seek  +/-=speed',
        ha='center', color='#1a4a5a', fontsize=6.5, fontfamily='monospace')
    speed_val = ax_mode.text(0.5, 0.05, '1.0x', ha='center', color='#3a6a7a',
                              fontsize=7, fontfamily='monospace')
    ax_mode.set_xticks([]); ax_mode.set_yticks([])

    # Tunneling
    ax_tun.set_xlim(0, 1); ax_tun.set_ylim(0, 1)
    ax_tun.set_title('WKB TUNNELING', color=C_TUNNEL, fontsize=7, pad=3, fontfamily='monospace')
    tun_bg   = ax_tun.barh(0.72, 1.0, height=0.22, color=C_DIM, align='center')
    tun_bar, = ax_tun.barh(0.72, 0.0, height=0.22, color=C_TUNNEL, align='center')
    tun_val  = ax_tun.text(0.5, 0.88, 'T_WKB 0.000', ha='center', color=C_TUNNEL,
                            fontsize=8, fontfamily='monospace', fontweight='bold')
    tun_cnt  = ax_tun.text(0.5, 0.45, 'COUNT: 0', ha='center', color=C_TUNNEL_HL,
                            fontsize=9, fontfamily='monospace', fontweight='bold')
    tun_cur  = ax_tun.text(0.5, 0.12, 'CURRENT: 0.0%', ha='center', color='#aa5500',
                            fontsize=7, fontfamily='monospace')
    ax_tun.set_xticks([]); ax_tun.set_yticks([])

    # Burst / glitch
    ax_burst.set_xlim(0, 1); ax_burst.set_ylim(0, 1)
    ax_burst.set_title('BURST  |  GLITCH', color=C_GLITCH, fontsize=7, pad=3, fontfamily='monospace')
    burst_bg  = ax_burst.barh(0.72, 1.0, height=0.22, color=C_DIM, align='center')
    burst_bar,= ax_burst.barh(0.72, 0.0, height=0.22, color=C_GLITCH, align='center')
    burst_val = ax_burst.text(0.5, 0.88, 'BURSTS 0', ha='center', color=C_GLITCH,
                               fontsize=8, fontfamily='monospace', fontweight='bold')
    glitch_bg  = ax_burst.barh(0.28, 1.0, height=0.22, color=C_DIM, align='center')
    glitch_bar,= ax_burst.barh(0.28, 0.0, height=0.22, color='#ff5500', align='center')
    glitch_val = ax_burst.text(0.5, 0.12, 'GLITCH ENV 0.000', ha='center', color='#884400',
                                fontsize=7, fontfamily='monospace')
    ax_burst.set_xticks([]); ax_burst.set_yticks([])

    # Event log
    ax_log.set_xlim(0, 1); ax_log.set_ylim(0, 1)
    ax_log.set_title('EVENT LOG', color='#2a5a6a', fontsize=7, pad=3, fontfamily='monospace')
    log_lines_txt = [
        ax_log.text(0.04, 0.88 - i * 0.18, '', ha='left', color='#1a4a5a',
                    fontsize=6.5, fontfamily='monospace')
        for i in range(5)
    ]
    ax_log.set_xticks([]); ax_log.set_yticks([])

    # ── Waveforms ──
    WAVE_LEN = 200
    wave_n  = np.zeros(WAVE_LEN)
    wave_t  = np.zeros(WAVE_LEN)
    wave_c  = np.zeros(WAVE_LEN)

    ax_wave_n.set_ylim(0, 0.5); ax_wave_n.set_xlim(0, WAVE_LEN)
    ax_wave_n.set_title('NOISE RMS', color=C_NOISE, fontsize=7, pad=2, fontfamily='monospace')
    wn_line, = ax_wave_n.plot(wave_n, color=C_NOISE, lw=1.0)
    ax_wave_n.fill_between(range(WAVE_LEN), wave_n, alpha=0.15, color=C_NOISE)
    ax_wave_n.set_xticks([]); ax_wave_n.set_yticks([])

    ax_wave_t.set_ylim(0, 1.0); ax_wave_t.set_xlim(0, WAVE_LEN)
    ax_wave_t.set_title('T_WKB MEAN', color=C_TUNNEL, fontsize=7, pad=2, fontfamily='monospace')
    wt_line, = ax_wave_t.plot(wave_t, color=C_TUNNEL, lw=1.0)
    ax_wave_t.set_xticks([]); ax_wave_t.set_yticks([])

    ax_wave_c.set_ylim(0.999, 1.001); ax_wave_c.set_xlim(0, WAVE_LEN)
    ax_wave_c.set_title('COHERENCE', color=C_TORUS, fontsize=7, pad=2, fontfamily='monospace')
    wc_line, = ax_wave_c.plot(wave_c, color=C_TORUS, lw=1.0)
    ax_wave_c.set_xticks([]); ax_wave_c.set_yticks([])

    # ── Log buffer ──
    log_buf = []

    def push_log(msg, color='#2a6a7a'):
        log_buf.insert(0, (msg, color))
        if len(log_buf) > 5:
            log_buf.pop()

    push_log('⚛  SYSTEM ONLINE', C_TORUS)
    push_log(f'   {n_q} qubits × {total_f} frames', '#1a5a6a')
    if has_tunnel:
        push_log('   WKB tunneling detected ✅', C_TUNNEL)

    # ── Keyboard ──
    def on_key(event):
        if event.key == ' ':
            state.toggle_play()
        elif event.key == 'm':
            state.next_mode()
        elif event.key == 'right':
            state.frame = min(total_f - 1, state.frame + 5)
        elif event.key == 'left':
            state.frame = max(0, state.frame - 5)
        elif event.key == '+' or event.key == '=':
            state.speed = min(8.0, state.speed * 1.5)
        elif event.key == '-':
            state.speed = max(0.1, state.speed / 1.5)

    fig.canvas.mpl_connect('key_press_event', on_key)

    # ──────────────────────────────────────────────────
    # UPDATE FUNCTION
    # ──────────────────────────────────────────────────
    _frame_counter = [0]

    def update(anim_frame):
        _frame_counter[0] += 1

        if state.playing:
            steps = max(1, round(state.speed))
            state.frame = (state.frame + steps) % total_f
        f = state.frame

        # ── Pick coordinate set by mode ──
        if state.mode == 'glitch' and has_glitch:
            cx, cy, cz = GX[f], GY[f], GZ[f]
        elif state.mode == 'tunnel' and has_tunnel:
            tp = TP[f]
            # Mix base and tunneled coords by T_wkb
            cx = X[f] + tp * (TX[f] - X[f])
            cy = Y[f] + tp * (TY[f] - Y[f])
            cz = Z[f] + tp * (TZ[f] - Z[f])
        else:
            cx, cy, cz = X[f], Y[f], Z[f]

        # ── Point colors by mode ──
        if state.mode == 'tunnel' and has_tunnel:
            tp = TP[f]
            # Cyan = blocked, orange = tunneling, green = classical
            colors = _cmap_cool_hot(tp)
            # Override classical qubits (tp==1.0) to green
            is_classical = (tp >= 0.999)
            colors[is_classical] = [0, 1, 0.53, 1]
        elif state.mode == 'coherence' and has_coher:
            sq = SQ[f]
            norm = np.clip((sq - 0.999) / 0.001, 0, 1)
            colors = _cmap_coherence(norm)
        elif state.mode == 'glitch':
            env = ENV[f]
            r = min(1.0, env * 3)
            colors = np.tile([r, 0.1, 0.2, 1.0], (n_q, 1))
        else:
            # Base: cool colormap by qubit index
            colors = plt.cm.cool(np.linspace(0, 1, n_q))

        # ── Singularity detection ──
        singularity_ids = set()
        if has_coher and f > 0:
            slice_ia = df.iloc[max(0, f-1):f+1]
            sings = _detect_singularities_silent(slice_ia, n_q)
            singularity_ids = {s['qubit'] for s in sings if isinstance(s, dict) and 'qubit' in s}
            if singularity_ids:
                for si in singularity_ids:
                    if 0 <= si < n_q:
                        colors[si] = [1.0, 0.0, 0.33, 1.0]

        # ── Update scatter ──
        pts = np.column_stack([cx, cy, cz])
        scat_points._offsets3d = (cx, cy, cz)
        scat_points.set_color(colors)
        sz = np.full(n_q, ms**2)
        if singularity_ids:
            for si in singularity_ids:
                if 0 <= si < n_q:
                    sz[si] = (ms * 3.5)**2
        scat_points.set_sizes(sz)

        # ── Update trails ──
        lb = max(0, f - state.lookback)
        for ti, qi in enumerate(range(0, n_q, trail_stride)):
            if state.mode == 'glitch' and has_glitch:
                tx_t, ty_t, tz_t = GX[lb:f+1, qi], GY[lb:f+1, qi], GZ[lb:f+1, qi]
                tcol = C_GLITCH
                talpha = min(0.9, ENV[f] * 3 + 0.15)
            elif state.mode == 'tunnel' and has_tunnel:
                tp_q  = TP[f, qi]
                tx_t  = X[lb:f+1, qi] + tp_q * (TX[lb:f+1, qi] - X[lb:f+1, qi])
                ty_t  = Y[lb:f+1, qi] + tp_q * (TY[lb:f+1, qi] - Y[lb:f+1, qi])
                tz_t  = Z[lb:f+1, qi] + tp_q * (TZ[lb:f+1, qi] - Z[lb:f+1, qi])
                tcol  = C_TUNNEL if tp_q > 0.3 else C_TORUS2
                talpha = 0.5 if tp_q > 0.3 else 0.2
            else:
                tx_t, ty_t, tz_t = X[lb:f+1, qi], Y[lb:f+1, qi], Z[lb:f+1, qi]
                tcol  = plt.cm.cool(qi / n_q)
                talpha = 0.35

            trail_lines[ti].set_data(tx_t, ty_t)
            trail_lines[ti].set_3d_properties(tz_t)
            trail_lines[ti].set_color(tcol)
            trail_lines[ti].set_alpha(talpha)

        # ── Quantum Leap detection ──
        cur_tunnel_cnt = int(TCNT[f]) if has_tunnel else 0
        leap_active = False
        if (cur_tunnel_cnt > state.prev_tunnel_count * 2.5
                and cur_tunnel_cnt > 3
                and (f - state.leap_frame) > state.leap_cooldown):
            state.leap_frame = f
            leap_active = True
            push_log(f'⟿ QUANTUM LEAP  frame={f}  cnt={cur_tunnel_cnt}', C_TUNNEL)

        state.prev_tunnel_count = cur_tunnel_cnt

        # Leap halo effect
        if leap_active and has_tunnel:
            hot_q = int(np.argmax(TP[f]))
            halo_scat._offsets3d = ([cx[hot_q]], [cy[hot_q]], [cz[hot_q]])
            halo_scat.set_alpha(0.9)
            halo_scat.set_color(C_TUNNEL)
            halo_scat.set_sizes([800])
        else:
            frames_since_leap = f - state.leap_frame
            alpha_decay = max(0.0, 0.9 - frames_since_leap * 0.05)
            halo_scat.set_alpha(alpha_decay)

        # ── 3D camera ──
        azim_base = 30
        leap_wobble = 0
        if (f - state.leap_frame) < 20:
            leap_wobble = np.sin((f - state.leap_frame) * 0.8) * 15
        ax3d.view_init(elev=32, azim=azim_base + f * 0.4 + leap_wobble)

        # ── Status text ──
        mode_display = {
            'base':      '>> BASE TORUS <<',
            'glitch':    '!! GLITCH MODE !!',
            'tunnel':    '<> TUNNEL VISION <>',
            'coherence': '◈  COHERENCE MAP  ◈',
        }
        mode_colors = {
            'base': C_WHITE, 'glitch': C_GLITCH,
            'tunnel': C_TUNNEL, 'coherence': C_GOLD
        }
        if singularity_ids:
            status_msg   = f'!! SINGULARITY: {len(singularity_ids)} NODES !!'
            status_color = C_SINGULARITY
        elif leap_active:
            status_msg   = '⟿  QUANTUM LEAP  —  BARRIER TRAVERSAL'
            status_color = C_TUNNEL
        else:
            status_msg   = mode_display[state.mode]
            status_color = mode_colors[state.mode]

        status_txt.set_text(
            f'[{status_msg}]\n'
            f'FRAME: {f:04d}/{total_f}  |  QUBITS: {n_q}'
        )
        status_txt.set_color(status_color)
        frame_txt.set_text(f'SPD {state.speed:.1f}x  |  {state.mode.upper()}')

        # ── Subtitle ──
        coh_now  = float(np.mean(SQ[f]))
        subtitle_txt.set_text(
            f'coherence {coh_now*100:.5f}%  |  '
            f'noise {NR[f]:.4f}  |  '
            f'vr_gain {VRG[f]:.4f}  |  '
            f'tunnel_cnt {cur_tunnel_cnt}  |  '
            f'bursts {int(BCNT[f])}'
        )

        # ── Side panels ──
        # Coherence bar (map 0.999–1.0 to 0–1)
        coh_norm = np.clip((coh_now - 0.999) / 0.001, 0, 1)
        coh_bar.set_width(coh_norm)
        coh_bar.set_color(_cmap_coherence(coh_norm))
        coh_val.set_text(f'{coh_now*100:.5f}%')
        coh_val.set_color(_cmap_coherence(coh_norm))
        coh_min_v = float(np.min(SQ[f]))
        coh_max_v = float(np.max(SQ[f]))
        coh_min_t.set_text(f'MIN\n{coh_min_v*100:.3f}%')
        coh_max_t.set_text(f'MAX\n{coh_max_v*100:.3f}%')

        # VR bar
        vr_norm = np.clip(VRG[f], 0, 1)
        vr_bar.set_width(vr_norm)
        vr_val.set_text(f'VR {vr_norm*100:.1f}%')
        noise_norm = np.clip(NR[f] / 0.5, 0, 1)
        noise_bar.set_width(noise_norm)
        noise_val.set_text(f'NOISE {NR[f]:.4f}')

        # Mode
        mode_val.set_text(state.mode.upper())
        mode_val.set_color(mode_colors[state.mode])
        speed_val.set_text(f'{state.speed:.2f}x  {"▶" if state.playing else "⏸"}')

        # Tunneling
        twkb_now  = TWKB[f]
        tun_norm  = np.clip(twkb_now * 5, 0, 1)
        tun_bar.set_width(tun_norm)
        tun_val.set_text(f'T_WKB {twkb_now:.4f}')
        tun_cnt.set_text(f'COUNT: {cur_tunnel_cnt}')
        tun_cur.set_text(f'CURRENT: {cur_tunnel_cnt/n_q*100:.1f}%')

        # Burst/glitch
        burst_now = int(BCNT[f])
        b_norm    = np.clip(burst_now / (n_q * 0.1), 0, 1)
        burst_bar.set_width(b_norm)
        burst_val.set_text(f'BURSTS {burst_now}')
        env_now   = ENV[f]
        g_norm    = np.clip(env_now, 0, 1)
        glitch_bar.set_width(g_norm)
        glitch_val.set_text(f'GLITCH ENV {env_now:.3f}')

        # Event log panel
        for li, lt in enumerate(log_lines_txt):
            if li < len(log_buf):
                lt.set_text(log_buf[li][0])
                lt.set_color(log_buf[li][1])
            else:
                lt.set_text('')

        # Periodic log events
        if f % 80 == 0:
            if burst_now > n_q * 0.05:
                push_log(f'⚡ BURST STORM  {burst_now} shocks  f={f}', C_GLITCH)
            elif coh_now >= 0.9999:
                push_log(f'🏆 GRAIL ZONE  {coh_now*100:.5f}%  f={f}', C_GOLD)
            elif cur_tunnel_cnt > n_q * 0.1:
                push_log(f'🌀 TUNNEL WAVE  {cur_tunnel_cnt} qubits  f={f}', C_TUNNEL)

        # ── Waveforms ──
        wave_n[:-1]  = wave_n[1:];  wave_n[-1]  = NR[f]
        wave_t[:-1]  = wave_t[1:];  wave_t[-1]  = TWKB[f]
        wave_c[:-1]  = wave_c[1:];  wave_c[-1]  = coh_now

        wn_line.set_ydata(wave_n)
        wt_line.set_ydata(wave_t)
        wc_line.set_ydata(wave_c)
        ax_wave_n.relim(); ax_wave_n.autoscale_view(scalex=False)
        ax_wave_t.relim(); ax_wave_t.autoscale_view(scalex=False)
        ax_wave_c.relim(); ax_wave_c.autoscale_view(scalex=False)

        # Leap: flash background for 8 frames
        if (f - state.leap_frame) < 8:
            alpha = max(0.0, 0.18 - (f - state.leap_frame) * 0.025)
            ax3d.set_facecolor((1.0, 0.42, 0.0, alpha))
        else:
            ax3d.set_facecolor(C_BG)

        return ([scat_points, halo_scat, status_txt, frame_txt, subtitle_txt,
                 coh_bar, coh_val, coh_min_t, coh_max_t,
                 vr_bar, vr_val, noise_bar, noise_val,
                 mode_val, speed_val,
                 tun_bar, tun_val, tun_cnt, tun_cur,
                 burst_bar, burst_val, glitch_bar, glitch_val,
                 wn_line, wt_line, wc_line]
                + trail_lines + log_lines_txt)

    # ──────────────────────────────────────────────────
    # Keyboard help overlay
    # ──────────────────────────────────────────────────
    fig.text(0.005, 0.01,
        'SPACE=pause  M=view  ←/→=seek  +/-=speed  Q=quit',
        color='#0a2a3a', fontsize=6.5, fontfamily='monospace')

    # Title decoration lines
    fig.add_artist(plt.Line2D([0.01, 0.99], [0.97, 0.97], color=C_DIM, lw=0.5,
                               transform=fig.transFigure))
    fig.add_artist(plt.Line2D([0.01, 0.99], [0.035, 0.035], color=C_DIM, lw=0.5,
                               transform=fig.transFigure))

    # ──────────────────────────────────────────────────
    # Run animation
    # ──────────────────────────────────────────────────
    interval = 20   # ms between frames (~50fps target)
    ani = FuncAnimation(
        fig, update,
        frames=total_f,
        interval=interval,
        blit=False,     # blit=True breaks 3D in many backends
        repeat=True,
    )

    print("\n⌨️   Controls:")
    print("     SPACE   — play / pause")
    print("     M       — cycle view mode (base → glitch → tunnel → coherence)")
    print("     ← / →   — seek ±5 frames")
    print("     + / -   — speed up / slow down")
    print("     Q       — quit\n")
    print(f"🎬  Starting player... ({total_f} frames, {n_q} qubits)")

    plt.tight_layout(rect=[0, 0.02, 1, 0.96])
    plt.show()


# ──────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='HARPIA V24.3 — Quantum Torus Player')
    parser.add_argument('file', nargs='?', default=None,
                        help='Path to .parquet or .csv file (auto-detected if omitted)')
    args = parser.parse_args()
    player_harpia_v24(file_path=args.file)