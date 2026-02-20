# ==================================================================================
# script: harpia_py5_viewer.py
# 🐦 HARPIA QUANTUM LABS | PY5 3D VISUALIZER
# 👁️ VIEW: Parquet Data Reader & Toroidal 3D Weaver
# ==================================================================================

import py5
import pandas as pd
import numpy as np
import sys

# --- VARIÁVEIS GLOBAIS ---
FILE_NAME = "telemetria_v22_cirq_tunnel.parquet"
df = None
data_coords = None
total_frames = 0
n_qubits = 0
current_frame = 0

is_paused = False
trail_length = 15  # Tamanho do "rastro" de luz (cauda do cometa)

def load_parquet_data():
    global df, data_coords, total_frames, n_qubits
    print(f"⚡ Lendo telemetria Quântica: {FILE_NAME}...")
    
    try:
        df = pd.read_parquet(FILE_NAME)
    except Exception as e:
        print(f"❌ Erro ao ler o arquivo: {e}")
        sys.exit()

    total_frames = len(df)
    cols = df.columns
    
    # Prioriza as coordenadas tuneladas (V22). Se não achar, usa as coordenadas base.
    base_prefix = '_tx' if 'q0_tx' in cols else '_x'
    
    # Conta quantos qubits existem contando as colunas que terminam com o sufixo X
    x_cols = [c for c in cols if c.startswith('q') and c.endswith(base_prefix)]
    n_qubits = len(x_cols)
    
    print(f"✅ Arquivo Carregado! Frames: {total_frames} | Qubits/Modos: {n_qubits}")
    
    # Pré-aloca uma matriz Numpy 3D para leitura ultrarrápida no loop draw()
    # Formato: [Frame, Qubit, Coordenada(X, Y, Z)]
    data_coords = np.zeros((total_frames, n_qubits, 3))
    
    prefix = '_t' if base_prefix == '_tx' else '_'
    
    print("🧊 Compilando matriz de renderização 3D...")
    for i in range(n_qubits):
        data_coords[:, i, 0] = df[f'q{i}{prefix}x'].values
        data_coords[:, i, 1] = df[f'q{i}{prefix}y'].values
        data_coords[:, i, 2] = df[f'q{i}{prefix}z'].values
    print("🚀 Pronto para inicializar o py5 Engine.")

def setup():
    py5.size(1536, 864, py5.P3D) # Engine 3D Ativada
    py5.window_title("Harpia V22 - Diamond Torus (py5)")
    
    load_parquet_data()
    
    # HSB: Hue (Matiz), Saturation (Saturação), Brightness (Brilho), Alpha (Transparência)
    py5.color_mode(py5.HSB, 360, 100, 100, 100)
    # Define a fonte para o HUD
    py5.text_font(py5.create_font("Courier New", 18))

def draw():
    global current_frame
    
    py5.background(5) # Fundo quase preto (vácuo)
    
    # -------------------------------------------------------------
    # 1. RENDERIZAÇÃO DO HUD (2D - Fixo na tela)
    # -------------------------------------------------------------
    py5.hint(py5.DISABLE_DEPTH_TEST) # Desativa 3D temporariamente
    py5.fill(180, 100, 100) # Ciano
    py5.text(f"HARPIA V22 | TORUS WEAVER", 20, 30)
    py5.fill(0, 0, 100) # Branco
    py5.text(f"FRAME:  {current_frame} / {total_frames}", 20, 60)
    py5.text(f"QUBITS: {n_qubits}", 20, 85)
    
    if is_paused:
        py5.fill(0, 100, 100) # Vermelho
        py5.text("== PAUSED ==", 20, 115)
        
    py5.hint(py5.ENABLE_DEPTH_TEST) # Reativa o 3D
    
    # -------------------------------------------------------------
    # 2. MANIPULAÇÃO DA CÂMERA E MUNDO 3D
    # -------------------------------------------------------------
    # Move a origem (0,0,0) para o centro da janela
    py5.translate(py5.width / 2, py5.height / 2, 0)
    
    # Interação com o Mouse (Giro livre)
    rot_y = py5.remap(py5.mouse_x, 0, py5.width, -py5.PI, py5.PI)
    rot_x = py5.remap(py5.mouse_y, 0, py5.height, py5.PI, -py5.PI)
    py5.rotate_x(rot_x)
    py5.rotate_y(rot_y)
    
    # Auto-rotação sutil no eixo Z para ver o anel girando
    py5.rotate_z(py5.frame_count * 0.002)
    
    # Escala para caber o Toro na tela (O raio R é 21 no seu script, vamos multiplicar por 12)
    py5.scale(12)
    
    # -------------------------------------------------------------
    # 3. DESENHO DOS QUBITS E RASTROS (TRAILS)
    # -------------------------------------------------------------
    py5.stroke_weight(2)
    py5.no_fill()
    
    for i in range(n_qubits):
        # Cria uma variação de cor entre Ciano (180) e Azul/Magenta para diferenciar as linhas
        hue = py5.remap(i, 0, n_qubits, 160, 240) 
        
        # Desenha a linha de rastro (Cometa)
        py5.begin_shape(py5.LINE_STRIP)
        for offset in range(trail_length, -1, -1):
            f_idx = current_frame - offset
            if f_idx < 0: 
                continue # Pula frames negativos no início
                
            x, y, z = data_coords[f_idx, i]
            
            # Fade out do rastro (transparência diminui na cauda)
            alpha = py5.remap(offset, trail_length, 0, 0, 100)
            py5.stroke(hue, 80, 100, alpha)
            
            # py5 inverte os eixos. Y do Processing é pra baixo. 
            # Invertemos o Z do Harpia para ser o Y no py5 (altura).
            py5.vertex(x, -z, y) 
            
        py5.end_shape()
        
        # Ponto principal (a "cabeça" do qubit atual) brilhante e branco
        curr_x, curr_y, curr_z = data_coords[current_frame, i]
        py5.stroke_weight(5)
        py5.stroke(0, 0, 100) # Branco puro
        py5.point(curr_x, -curr_z, curr_y)
        py5.stroke_weight(2) # Restaura espessura para a próxima iteração
        
    # -------------------------------------------------------------
    # 4. CONTROLE DE TEMPO
    # -------------------------------------------------------------
    if not is_paused:
        # Pula de 2 em 2 frames para acelerar a visualização, se desejar. Mude para +1 para mais suave.
        current_frame = (current_frame + 2) % total_frames

def key_pressed():
    global is_paused
    # Aperte ESPAÇO para pausar/despausar a animação
    if py5.key == ' ':
        is_paused = not is_paused

py5.run_sketch()