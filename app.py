# ==============================================================================
# KILLWATT — мониторинг энергопотребления и умный советник по экономии
# ==============================================================================
# Какие библиотеки используем и зачем:
# - pathlib  : ищет файлы в той же папке, где лежит этот скрипт
# - base64   : кодирует картинку логотипа, чтобы вставить рядом с названием
# - json     : читает настройки счётчика (тарифы, лимит и список приборов)
# - pandas   : работает с таблицами (как Excel внутри Python)
# - plotly   : рисует интерактивные графики
# - streamlit: превращает обычный Python-скрипт в веб-сайт
# ==============================================================================

from pathlib import Path
import base64
import json
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

# ------------------------------------------------------------------------------
# ШАГ 1. ПОИСК ЛОГОТИПА, НАСТРОЙКА СТРАНИЦЫ И ЦВЕТОВОЙ ТЕМЫ
# ------------------------------------------------------------------------------
folder = Path(__file__).parent

# Ищем файл логотипа рядом со скриптом (подойдёт logo.png, logo.jpg или исходное имя)
logo_path = None
for candidate in [
    'logo.png',
    'logo_2.png',
    'logo.jpg',
    'logo.jpeg',
    'logo.webp',
    'gggOQXy1TeUCbyWDLlOXMJy6YK5-ZbiS2ee978KvKRZNUVssd4ccAphyNcWcITMq1Xg1I8UP_sNohXYZQ69CnoeP_3.jpg',
    'gggOQXy1TeUCbyWDLlOXMJy6YK5-ZbiS2ee978KvKRZNUVssd4ccAphyNcWcITMq1Xg1I8UP_sNohXYZQ69CnoeP_2.jpg',
    'gggOQXy1TeUCbyWDLlOXMJy6YK5-ZbiS2ee978KvKRZNUVssd4ccAphyNcWcITMq1Xg1I8UP_sNohXYZQ69CnoeP.jpg',
]:
    if (folder / candidate).exists():
        logo_path = folder / candidate
        break

# Ставим ваш логотип на иконку вкладки браузера (если файл найден)
st.set_page_config(
    page_title='KILLWATT',
    page_icon=str(logo_path) if logo_path else '🔌',
    layout='wide',
)

BLUE = '#1755a5'

st.markdown("""
<style>
.stApp { background: #ffffff; color: #16365d; }
[data-testid="stSidebar"] { background: #edf5ff; }
h1, h2, h3, [data-testid="stMetricValue"] { color: #1755a5 !important; }
[data-testid="stMetric"] { background: #edf5ff; padding: 16px; border-radius: 12px; }
</style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# ШАГ 2. ЗАГРУЗКА ФАЙЛОВ (СВОИ ФАЙЛЫ ИЛИ ФАЙЛЫ ПО УМОЛЧАНИЮ ИЗ ПАПКИ)
# ------------------------------------------------------------------------------
default_csv = folder / 'smart_meter_telemetry_updated.csv'
if not default_csv.exists():
    default_csv = folder / 'smart_meter_telemetry.csv'

default_json = folder / 'meter_devices.json'
if not default_json.exists():
    default_json = folder / 'meter-devices.json'

with st.sidebar:
    st.header('📂 Файлы данных')
    with st.expander('Загрузить свои файлы (CSV / JSON)'):
        uploaded_csv = st.file_uploader('Показания счётчика (.csv)', type=['csv'])
        uploaded_json = st.file_uploader('Настройки приборов (.json)', type=['json'])

try:
    if uploaded_csv is not None:
        data = pd.read_csv(uploaded_csv, sep=';', encoding='utf-8-sig')
        csv_source_name = uploaded_csv.name
    else:
        data = pd.read_csv(default_csv, sep=';', encoding='utf-8-sig')
        csv_source_name = default_csv.name

    if uploaded_json is not None:
        config = json.load(uploaded_json)
        json_source_name = uploaded_json.name
    else:
        config = json.loads(default_json.read_text(encoding='utf-8'))
        json_source_name = default_json.name
except (OSError, ValueError, KeyError) as error:
    st.error(f'Не удалось прочитать файлы данных: {error}')
    st.stop()

# ------------------------------------------------------------------------------
# ШАГ 3. ОЧИСТКА ТАБЛИЦЫ И РУЧНОЕ ДОБАВЛЕНИЕ ПОКАЗАНИЙ
# ------------------------------------------------------------------------------
data['timestamp'] = pd.to_datetime(data['timestamp'], errors='coerce')
for col in ['energy_kwh', 'power_kw']:
    data[col] = pd.to_numeric(data[col], errors='coerce')

data = data.dropna(subset=['timestamp', 'device_id', 'energy_kwh', 'power_kw'])
data = data.drop_duplicates(subset=['timestamp', 'device_id'])

data['state'] = data['state'].astype(str).str.strip()
data['state'] = data['state'].replace({'Компрессор': 'Ожидание'})

day_rate = float(config['day_tariff_rub_kwh'])      # 6.40 ₽/кВт·ч (07:00–23:00)
night_rate = float(config['night_tariff_rub_kwh'])  # 2.85 ₽/кВт·ч (23:00–07:00)
limit = float(config['monthly_limit_kwh'])          # 420 кВт·ч в месяц

devices = pd.DataFrame(config['devices'])

if 'manual_rows' not in st.session_state:
    st.session_state['manual_rows'] = []

# Удобный список часов вместо ползунка
hour_options = [f'{h:02d}:00' for h in range(24)]

with st.sidebar:
    with st.expander('➕ Добавить показание вручную'):
        dev_names = devices['name'].tolist()
        new_dev_name = st.selectbox('Прибор', dev_names, key='add_dev')
        new_date = st.date_input(
            'Дата',
            value=data['timestamp'].dt.date.max(),
            format='DD.MM.YYYY',
            key='add_date',
        )
        new_time_str = st.selectbox('Время (час суток)', hour_options, index=19, key='add_time')
        new_hour = int(new_time_str.split(':')[0])

        new_power = st.number_input('Мощность / расход за час (кВт·ч)', 0.01, 10.0, 1.50, step=0.1, key='add_power')
        new_state = st.selectbox('Состояние', ['Активен', 'Ожидание'], key='add_state')

        if st.button('Добавить в расчёт', use_container_width=True):
            dev_info = devices[devices['name'] == new_dev_name].iloc[0]
            new_zone = 'День' if 7 <= new_hour < 23 else 'Ночь'
            new_ts = pd.Timestamp(f'{new_date} {new_hour:02d}:00:00')

            st.session_state['manual_rows'].append({
                'timestamp': new_ts,
                'hour': new_hour,
                'tariff_zone': new_zone,
                'device_id': dev_info['device_id'],
                'device_name': dev_info['name'],
                'zone': dev_info['zone'],
                'state': new_state,
                'power_kw': float(new_power),
                'energy_kwh': float(new_power),
            })
            st.success('Показание добавлено!')

        if st.session_state['manual_rows']:
            st.caption(f"Добавлено вручную: {len(st.session_state['manual_rows'])}")
            if st.button('Сбросить добавленные', use_container_width=True):
                st.session_state['manual_rows'] = []
                st.rerun()

if st.session_state['manual_rows']:
    manual_df = pd.DataFrame(st.session_state['manual_rows'])
    data = pd.concat([data, manual_df], ignore_index=True)

# Объединяем показания со справочником из JSON по device_id
data = data.merge(
    devices[['device_id', 'name', 'rated_kw', 'shiftable']],
    on='device_id',
    how='left',
)
data['name'] = data['name'].fillna(data['device_name'])
data['shiftable'] = data['shiftable'].fillna(False)

data['date'] = data['timestamp'].dt.date
data['hour'] = data['timestamp'].dt.hour
data['rate'] = data['tariff_zone'].map({'День': day_rate, 'Ночь': night_rate})
data['cost'] = data['energy_kwh'] * data['rate']

if data.empty or data['rate'].isna().any():
    st.error('Таблица пуста или в столбце tariff_zone встретился неизвестный тариф.')
    st.stop()

# ------------------------------------------------------------------------------
# ШАГ 4. ШАПКА С ВАШИМ ЛОГОТИПОМ И ЕДИНЫЕ ФИЛЬТРЫ СЛЕВА
# ------------------------------------------------------------------------------
if logo_path is not None:
    ext = logo_path.suffix.lower().lstrip('.')
    mime = 'image/jpeg' if ext in ['jpg', 'jpeg'] else f'image/{ext}'
    logo_b64 = base64.b64encode(logo_path.read_bytes()).decode('utf-8')
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:14px;margin-bottom:6px;">
            <img src="data:{mime};base64,{logo_b64}"
                 style="width:66px;height:66px;object-fit:contain;border-radius:12px;">
            <div>
                <h1 style="margin:0;padding:0;line-height:1.1;color:#1755a5;">KILLWATT</h1>
                <div style="color:#4b6584;font-size:14px;margin-top:2px;">
                    Мониторинг энергопотребления и умный советник по экономии
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.title('KILLWATT')
    st.caption('Мониторинг энергопотребления и умный советник по экономии (положите logo.png рядом со скриптом)')

all_dates = sorted(data['date'].unique())
all_devices = devices['name'].tolist()

with st.sidebar:
    st.divider()
    st.header('⚙️ Настройки фильтра')

    period = st.date_input(
        'Период',
        value=(all_dates[0], all_dates[-1]),
        min_value=all_dates[0],
        max_value=all_dates[-1],
        format='DD.MM.YYYY',
    )

    tariff_choice = st.radio(
        'Тарифная зона',
        ['Все', 'День', 'Ночь'],
        horizontal=True,
    )

    chosen_devices = st.multiselect('Приборы', all_devices, default=all_devices)

    st.divider()
    st.write(f'**День (07:00–23:00):** {day_rate:.2f} ₽ / кВт·ч')
    st.write(f'**Ночь (23:00–07:00):** {night_rate:.2f} ₽ / кВт·ч')
    st.write(f'**Месячный лимит:** {limit:.0f} кВт·ч')

if tariff_choice == 'День':
    chosen_tariffs = ['День']
elif tariff_choice == 'Ночь':
    chosen_tariffs = ['Ночь']
else:
    chosen_tariffs = ['День', 'Ночь']

if isinstance(period, tuple):
    if len(period) == 2:
        start_date, end_date = period[0], period[1]
    elif len(period) == 1:
        start_date = end_date = period[0]
    else:
        start_date, end_date = all_dates[0], all_dates[-1]
else:
    start_date = end_date = period

if start_date == end_date:
    period_label = start_date.strftime('%d.%m.%Y')
    card_unit = '₽ / сутки'
else:
    period_label = f"{start_date.strftime('%d.%m.%Y')} – {end_date.strftime('%d.%m.%Y')}"
    card_unit = '₽ / период'

plan_data = data[data['date'].between(start_date, end_date)].copy()

mask = (
    data['date'].between(start_date, end_date)
    & data['name'].isin(chosen_devices)
    & data['tariff_zone'].isin(chosen_tariffs)
)
selected = data[mask].copy()

# ------------------------------------------------------------------------------
# ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ДЛЯ АККУРАТНЫХ ТАБЛИЦ
# ------------------------------------------------------------------------------
def show_table(df_table):
    config_cols = {}
    for col in df_table.columns:
        if 'кВт·ч' in col:
            config_cols[col] = st.column_config.NumberColumn(col, format='%.2f кВт·ч')
        elif '₽' in col:
            config_cols[col] = st.column_config.NumberColumn(col, format='%.2f ₽')
        elif 'кВт' in col:
            config_cols[col] = st.column_config.NumberColumn(col, format='%.2f кВт')
    st.dataframe(df_table, column_config=config_cols, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------------------
# ШАГ 5. ГЛАВНЫЕ КАРТОЧКИ (KPI) И ПРОГНОЗ ЛИМИТА
# ------------------------------------------------------------------------------
# Считаем прогноз через точное число часов (168 ч = 7.0 суток), чтобы добавление
# одного ручного замера на новую дату не занижало месячный прогноз
total_hours = max(1, data['timestamp'].nunique())
forecast_30d = data['energy_kwh'].sum() / (total_hours / 24.0) * 30
limit_percent = forecast_30d / limit * 100

period_days = max(1, (end_date - start_date).days + 1)
period_energy = selected['energy_kwh'].sum()
period_cost = selected['cost'].sum()
avg_per_day = period_energy / period_days

col1, col2, col3, col4 = st.columns(4)
col1.metric('Расход за период', f'{period_energy:.2f} кВт·ч')
col2.metric('Стоимость', f'{period_cost:.2f} ₽')
col3.metric('Среднее за сутки', f'{avg_per_day:.2f} кВт·ч')
col4.metric('Прогноз на 30 дней', f'{forecast_30d:.1f} кВт·ч')

if forecast_30d > limit:
    over_limit = forecast_30d - limit
    st.error(
        f'Внимание! Прогноз ({forecast_30d:.1f} кВт·ч = {limit_percent:.0f}% лимита) '
        f'превышает месячный лимит {limit:.0f} кВт·ч на {over_limit:.1f} кВт·ч.'
    )
else:
    st.success(
        f'Прогноз в норме: {forecast_30d:.1f} кВт·ч ({limit_percent:.0f}% от лимита {limit:.0f} кВт·ч).'
    )

# ------------------------------------------------------------------------------
# ШАГ 6. ИНТЕРАКТИВНЫЙ ПЛАН КВАРТИРЫ (ВЫБОР КОМНАТЫ ПО КЛИКУ НА СХЕМЕ)
# ------------------------------------------------------------------------------
st.header(f'План квартиры — расход за {period_label}')

rooms = [
    'Котельная',     # 0
    'Санузел',       # 1
    'Хоззона',       # 2
    'Гостиная',      # 3
    'Кухня',         # 4
    'Офис',          # 5
    'Рабочая зона',  # 6
]

room_map = {
    'DEV-01': [0, 1],
    'DEV-02': [3, 5],
    'DEV-03': [2, 4],
    'DEV-04': [4],
    'DEV-05': [5, 6],
    'DEV-06': [0, 1, 2, 3, 4, 5, 6],
}

# 1. Считаем расход и стоимость по каждой комнате за период из левого фильтра
room_energy = [0.0] * len(rooms)
room_cost = [0.0] * len(rooms)

for device_id, group in plan_data.groupby('device_id'):
    device_rooms = room_map.get(device_id, [])
    if len(device_rooms) > 0:
        part_energy = group['energy_kwh'].sum() / len(device_rooms)
        part_cost = group['cost'].sum() / len(device_rooms)
        for room_idx in device_rooms:
            room_energy[room_idx] += part_energy
            room_cost[room_idx] += part_cost

# 2. Заранее собираем статистику по всем 7 комнатам, чтобы при клике
#    она открывалась мгновенно без перезагрузки всей страницы
total_plan_kwh = sum(room_energy)
room_details = []

for idx, room_name in enumerate(rooms):
    share_pct = round(room_energy[idx] / total_plan_kwh * 100, 1) if total_plan_kwh > 0 else 0.0
    dev_list = []
    hourly_cost = [0.0] * 24

    for device_id, z_list in room_map.items():
        if idx in z_list:
            share_k = 1.0 / len(z_list)
            sub = plan_data[plan_data['device_id'] == device_id]
            if not sub.empty:
                rkwh = sub['energy_kwh'].sum() * share_k
                rcost = sub['cost'].sum() * share_k
                dev_list.append({
                    'name': str(sub['name'].iloc[0]),
                    'share': f'{int(round(share_k * 100))}%',
                    'kwh': round(float(rkwh), 2),
                    'cost': round(float(rcost), 2),
                })
                for h, hc in sub.groupby('hour')['cost'].sum().items():
                    hourly_cost[int(h)] += float(hc) * share_k

    dev_list.sort(key=lambda item: item['kwh'], reverse=True)
    room_details.append({
        'name': room_name,
        'kwh': round(float(room_energy[idx]), 2),
        'cost': round(float(room_cost[idx]), 2),
        'share': share_pct,
        'devices': dev_list,
        'hourly_cost': [round(val, 2) for val in hourly_cost],
    })

room_boxes = [
    {'x': 170, 'y': 75,  'w': 120, 'h': 100, 'card_x': 5,   'card_y': 95,  'side': 'left',  'label': 'Котёл'},
    {'x': 290, 'y': 75,  'w': 120, 'h': 100, 'card_x': 275, 'card_y': 5,   'side': 'top',   'label': 'Водонагреватель'},
    {'x': 410, 'y': 75,  'w': 120, 'h': 100, 'card_x': 545, 'card_y': 95,  'side': 'right', 'label': 'Стиральная машина'},
    {'x': 170, 'y': 220, 'w': 180, 'h': 120, 'card_x': 5,   'card_y': 250, 'side': 'left',  'label': 'Кондиционер'},
    {'x': 350, 'y': 220, 'w': 180, 'h': 120, 'card_x': 545, 'card_y': 250, 'side': 'right', 'label': 'Холодильник, ПММ'},
    {'x': 170, 'y': 340, 'w': 180, 'h': 110, 'card_x': 5,   'card_y': 365, 'side': 'left',  'label': 'ПК, кондиционер'},
    {'x': 350, 'y': 340, 'w': 180, 'h': 110, 'card_x': 545, 'card_y': 365, 'side': 'right', 'label': 'ПК и мониторы'},
]

icons = [
    '<rect x="0" y="0" width="25" height="38" rx="8"/><circle cx="12" cy="29" r="3"/>',
    '<rect x="0" y="0" width="62" height="25" rx="8"/><rect x="6" y="5" width="50" height="15" rx="5"/>',
    '<rect width="35" height="35" rx="3"/><circle cx="17" cy="17" r="12"/>',
    '<rect width="30" height="50" rx="5"/><rect x="30" y="30" width="50" height="20" rx="5"/><rect x="55" width="55" height="10"/>',
    '<rect width="30" height="45"/><path d="M0 15 H30"/><rect x="40" width="75" height="25"/><circle cx="55" cy="12" r="7"/><circle cx="75" cy="12" r="7"/>',
    '<rect width="100" height="28"/><rect x="10" y="4" width="30" height="12"/><rect x="50" y="4" width="30" height="12"/><circle cx="50" cy="42" r="10"/>',
    '<rect width="100" height="28"/><rect x="10" y="4" width="30" height="12"/><rect x="50" y="4" width="30" height="12"/><circle cx="50" cy="42" r="10"/>',
]

max_room_energy = max(room_energy) if max(room_energy) > 0 else 1.0

svg_parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 700 465" '
    'style="width:100%;height:455px;display:block;margin:0 auto;font-family:Arial,sans-serif;background:white">',
    '<rect x="170" y="75" width="360" height="375" fill="#edf5ff" stroke="#1755a5" stroke-width="4"/>',
    '<text x="350" y="203" text-anchor="middle" fill="#1755a5" font-size="12" font-weight="bold">Коридор</text>',
]

# Рисуем комнаты: каждая обёрнута в кликабельную группу onclick="selectRoom(i)"
for i, box in enumerate(room_boxes):
    x, y, w, h = box['x'], box['y'], box['w'], box['h']
    ratio = room_energy[i] / max_room_energy
    if ratio >= 0.70:
        room_fill = '#ffe4e6'
    elif ratio >= 0.35:
        room_fill = '#fef3c7'
    else:
        room_fill = '#ecfdf5'

    svg_parts.append(f'<g class="room-hit" onclick="selectRoom({i})">')
    svg_parts.append(
        f'<rect id="room-rect-{i}" x="{x}" y="{y}" width="{w}" height="{h}" '
        f'fill="{room_fill}" stroke="{BLUE}" stroke-width="3"/>'
    )
    svg_parts.append(f'<text x="{x + w/2}" y="{y + 17}" text-anchor="middle" font-size="12" font-weight="bold" fill="{BLUE}">{rooms[i]}</text>')
    svg_parts.append(f'<text x="{x + w/2}" y="{y + 32}" text-anchor="middle" font-size="10" fill="#16365d">{box["label"]}</text>')
    svg_parts.append(f'<g transform="translate({x + 12},{y + 43})" fill="#dbeafe" stroke="{BLUE}" stroke-width="1.2">{icons[i]}</g>')

    door_x = x + w - 35
    if i < 3:
        door_y = y + h
        svg_parts.append(f'<path d="M{door_x} {door_y} h25" stroke="{room_fill}" stroke-width="5"/>')
        svg_parts.append(f'<path d="M{door_x} {door_y} v-22 q25 0 25 22" fill="none" stroke="{BLUE}"/>')
    else:
        door_y = y
        svg_parts.append(f'<path d="M{door_x} {door_y} h25" stroke="{room_fill}" stroke-width="5"/>')
        svg_parts.append(f'<path d="M{door_x} {door_y} v22 q25 0 25 -22" fill="none" stroke="{BLUE}"/>')
    svg_parts.append('</g>')

# Рисуем выносные карточки: по ним тоже можно кликать для выбора комнаты
for i, box in enumerate(room_boxes):
    x, y, w, h = box['x'], box['y'], box['w'], box['h']
    cx, cy = box['card_x'], box['card_y']

    if box['side'] == 'left':
        wall_x, wall_y = x, y + h / 2
        card_x, card_y = cx + 150, cy + 30
    elif box['side'] == 'right':
        wall_x, wall_y = x + w, y + h / 2
        card_x, card_y = cx, cy + 30
    else:
        wall_x, wall_y = x + w / 2, y
        card_x, card_y = cx + 75, cy + 60

    svg_parts.append(f'<g class="room-hit" onclick="selectRoom({i})">')
    svg_parts.append(f'<line x1="{wall_x}" y1="{wall_y}" x2="{card_x}" y2="{card_y}" stroke="#4285c5" stroke-width="1.5"/>')
    svg_parts.append(
        f'<rect id="card-rect-{i}" x="{cx}" y="{cy}" width="150" height="60" rx="7" '
        f'fill="white" stroke="#8ab5e8" stroke-width="1.5"/>'
    )
    svg_parts.append(
        f'<g fill="{BLUE}">'
        f'<text x="{cx + 9}" y="{cy + 15}" font-size="11">{rooms[i]}</text>'
        f'<text x="{cx + 9}" y="{cy + 34}" font-size="15" font-weight="bold">{room_energy[i]:.2f} кВт·ч</text>'
        f'<text x="{cx + 9}" y="{cy + 51}" font-size="12">{room_cost[i]:.2f} {card_unit}</text>'
        f'</g>'
    )
    svg_parts.append('</g>')

svg_parts.append('</svg>')
svg_markup = ''.join(svg_parts)
room_data_json = json.dumps(room_details, ensure_ascii=False)
period_label_json = json.dumps(period_label, ensure_ascii=False)

# Единый интерактивный блок: кликабельный план + мгновенная статистика выбранной комнаты
interactive_plan_html = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; color: #16365d; background: #fff; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; padding: 0 4px; flex-wrap: wrap; gap: 8px; }}
  .hint {{ font-size: 13px; color: #4b6584; }}
  .btn-group {{ display: flex; gap: 8px; }}
  .btn {{ background: #edf5ff; color: #1755a5; border: 1px solid #93c5fd; border-radius: 8px; padding: 5px 12px; font-size: 12px; font-weight: 600; cursor: pointer; transition: 0.15s; }}
  .btn:hover {{ background: #dbeafe; }}
  .btn.active {{ background: #1755a5; color: #ffffff; border-color: #1755a5; }}
  .room-hit {{ cursor: pointer; transition: opacity 0.15s; }}
  .room-hit:hover {{ opacity: 0.85; }}
  .panel {{ margin-top: 10px; border: 1px solid #cbd5e1; border-radius: 12px; padding: 14px 18px; background: #f8fbff; }}
  .panel-empty {{ text-align: center; padding: 20px 12px; color: #4b6584; font-size: 14px; }}
  .panel-title {{ font-size: 17px; font-weight: 700; color: #1755a5; margin: 0 0 10px 0; }}
  .kpis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 12px; }}
  .kpi {{ background: #edf5ff; border-radius: 10px; padding: 10px 14px; }}
  .kpi-lbl {{ font-size: 12px; color: #4b6584; }}
  .kpi-val {{ font-size: 19px; font-weight: 700; color: #1755a5; margin-top: 2px; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1.25fr; gap: 16px; align-items: start; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; background: #fff; border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0; }}
  th, td {{ padding: 6px 10px; text-align: left; border-bottom: 1px solid #eef2f6; }}
  th {{ background: #edf5ff; color: #1755a5; font-weight: 600; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  .chart-box {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; }}
  .chart-title {{ font-size: 12px; font-weight: 600; color: #1755a5; margin-bottom: 6px; display: flex; justify-content: space-between; }}
  .bars {{ display: flex; align-items: flex-end; height: 110px; gap: 3px; padding-top: 8px; }}
  .bar-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; }}
  .bar {{ width: 100%; border-radius: 3px 3px 0 0; min-height: 2px; transition: height 0.25s ease; }}
  .bar-day {{ background: #1755a5; }}
  .bar-night {{ background: #91c5ff; }}
  .bar-lbl {{ font-size: 9px; color: #64748b; margin-top: 3px; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="hint">🖱️ Нажмите на любую комнату или карточку на плане, чтобы открыть её статистику</div>
    <div class="btn-group">
      <button class="btn" id="tour-btn" onclick="toggleTour()">▶ Автопоказ комнат</button>
      <button class="btn" id="reset-btn" onclick="clearSelection()" style="display:none;">✕ Сбросить выбор</button>
    </div>
  </div>

  {svg_markup}

  <div id="room-panel" class="panel">
    <div class="panel-empty">
      Нажмите на любую комнату на схеме выше (например, <b>Котельная</b> или <b>Кухня</b>) — здесь появятся её приборы и график стоимости по часам.
    </div>
  </div>

<script>
  const ROOMS = {room_data_json};
  const PERIOD_LABEL = {period_label_json};
  let activeIdx = null;
  let tourTimer = null;

  function updateHighlights() {{
    for (let i = 0; i < ROOMS.length; i++) {{
      const r = document.getElementById('room-rect-' + i);
      const c = document.getElementById('card-rect-' + i);
      if (!r || !c) continue;
      if (i === activeIdx) {{
        r.setAttribute('stroke', '#0b2e63');
        r.setAttribute('stroke-width', '5.5');
        c.setAttribute('stroke', '#1755a5');
        c.setAttribute('stroke-width', '2.8');
      }} else {{
        r.setAttribute('stroke', '#1755a5');
        r.setAttribute('stroke-width', '3');
        c.setAttribute('stroke', '#8ab5e8');
        c.setAttribute('stroke-width', '1.5');
      }}
    }}
  }}

  function renderPanel(idx) {{
    const panel = document.getElementById('room-panel');
    const resetBtn = document.getElementById('reset-btn');
    if (idx === null) {{
      resetBtn.style.display = 'none';
      panel.innerHTML = '<div class="panel-empty">Нажмите на любую комнату на схеме выше (например, <b>Котельная</b> или <b>Кухня</b>) — здесь появятся её приборы и график стоимости по часам.</div>';
      return;
    }}

    resetBtn.style.display = 'inline-block';
    const d = ROOMS[idx];
    const maxH = Math.max(...d.hourly_cost, 0.01);

    let rowsHtml = '';
    for (const dev of d.devices) {{
      rowsHtml += `<tr>
        <td>${{dev.name}}</td>
        <td class="num">${{dev.share}}</td>
        <td class="num">${{dev.kwh.toFixed(2)}} кВт·ч</td>
        <td class="num">${{dev.cost.toFixed(2)}} ₽</td>
      </tr>`;
    }}

    let barsHtml = '';
    for (let h = 0; h < 24; h++) {{
      const val = d.hourly_cost[h];
      const pct = Math.max(2, Math.round((val / maxH) * 100));
      const isDay = (h >= 7 && h < 23);
      const cls = isDay ? 'bar-day' : 'bar-night';
      const lbl = (h % 3 === 0) ? String(h).padStart(2, '0') : '';
      barsHtml += `<div class="bar-col" title="${{String(h).padStart(2,'0')}}:00 — ${{val.toFixed(2)}} ₽ (${{isDay ? 'День' : 'Ночь'}})">
        <div class="bar ${{cls}}" style="height:${{pct}}%;"></div>
        <div class="bar-lbl">${{lbl}}</div>
      </div>`;
    }}

    panel.innerHTML = `
      <h3 class="panel-title">Комната: ${{d.name}} (${{PERIOD_LABEL}})</h3>
      <div class="kpis">
        <div class="kpi"><div class="kpi-lbl">Расход комнаты</div><div class="kpi-val">${{d.kwh.toFixed(2)}} кВт·ч</div></div>
        <div class="kpi"><div class="kpi-lbl">Стоимость комнаты</div><div class="kpi-val">${{d.cost.toFixed(2)}} ₽</div></div>
        <div class="kpi"><div class="kpi-lbl">Доля в квартире</div><div class="kpi-val">${{d.share.toFixed(1)}}%</div></div>
      </div>
      <div class="grid2">
        <div>
          <table>
            <thead><tr><th>Прибор</th><th class="num">Доля</th><th class="num">Расход</th><th class="num">Стоимость</th></tr></thead>
            <tbody>${{rowsHtml}}</tbody>
          </table>
        </div>
        <div class="chart-box">
          <div class="chart-title">
            <span>Стоимость по часам суток (₽)</span>
            <span style="font-weight:400;color:#64748b;">■ День &nbsp; <span style="color:#91c5ff;">■</span> Ночь</span>
          </div>
          <div class="bars">${{barsHtml}}</div>
        </div>
      </div>
    `;
  }}

  function selectRoom(idx) {{
    activeIdx = (activeIdx === idx) ? null : idx;
    updateHighlights();
    renderPanel(activeIdx);
  }}

  function clearSelection() {{
    stopTour();
    activeIdx = null;
    updateHighlights();
    renderPanel(null);
  }}

  function stopTour() {{
    if (tourTimer !== null) {{
      clearInterval(tourTimer);
      tourTimer = null;
    }}
    const btn = document.getElementById('tour-btn');
    btn.classList.remove('active');
    btn.textContent = '▶ Автопоказ комнат';
  }}

  function toggleTour() {{
    if (tourTimer !== null) {{
      stopTour();
      return;
    }}
    const btn = document.getElementById('tour-btn');
    btn.classList.add('active');
    btn.textContent = '⏸ Остановить автопоказ';
    let step = (activeIdx === null) ? 0 : (activeIdx + 1) % ROOMS.length;
    activeIdx = step;
    updateHighlights();
    renderPanel(activeIdx);
    tourTimer = setInterval(() => {{
      step = (step + 1) % ROOMS.length;
      activeIdx = step;
      updateHighlights();
      renderPanel(activeIdx);
    }}, 2200);
  }}
</script>
</body>
</html>
"""

components.html(interactive_plan_html, height=790, scrolling=False)

st.caption(
    f'План показывает расход за выбранный слева период ({period_label}). '
    'Цвета: зелёный — низкая нагрузка, жёлтый — средняя, красный — максимальная.'
)

with st.expander('Показать сводную таблицу по всем 7 комнатам'):
    room_table = pd.DataFrame({
        'Помещение': rooms,
        'Расход, кВт·ч': room_energy,
        'Стоимость, ₽': room_cost,
    }).sort_values('Расход, кВт·ч', ascending=False)
    show_table(room_table)

# ------------------------------------------------------------------------------
# ПРОВЕРКА ПЕРЕД ОБЩЕЙ АНАЛИТИКОЙ
# ------------------------------------------------------------------------------
if selected.empty:
    st.info('По выбранным фильтрам нет данных. Отметьте хотя бы один прибор в меню слева.')
    st.stop()

# ------------------------------------------------------------------------------
# ШАГ 7. ПОТРЕБЛЕНИЕ ПО ДНЯМ И СТОИМОСТЬ ЗА КАЖДЫЙ ЧАС СУТОК
# ------------------------------------------------------------------------------
st.header('Потребление по дням и стоимость по часам суток')

chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader('Расход по дням (кВт·ч)')
    by_day = selected.groupby(['date', 'tariff_zone'], as_index=False)['energy_kwh'].sum()
    fig_day = px.bar(
        by_day,
        x='date',
        y='energy_kwh',
        color='tariff_zone',
        color_discrete_map={'День': '#1755a5', 'Ночь': '#91c5ff'},
        labels={'date': 'Дата', 'energy_kwh': 'кВт·ч', 'tariff_zone': 'Тариф'},
    )
    fig_day.update_xaxes(tickformat='%d.%m.%Y')
    fig_day.update_layout(margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_day, use_container_width=True)

with chart_col2:
    st.subheader('Стоимость за каждый час суток (₽)')
    by_hour = selected.groupby(['hour', 'tariff_zone'], as_index=False).agg(
        energy_kwh=('energy_kwh', 'sum'),
        cost=('cost', 'sum'),
    )
    fig_hour_cost = px.bar(
        by_hour,
        x='hour',
        y='cost',
        color='tariff_zone',
        color_discrete_map={'День': '#1755a5', 'Ночь': '#91c5ff'},
        labels={'hour': 'Час суток', 'cost': 'Стоимость, ₽', 'tariff_zone': 'Тариф'},
    )
    fig_hour_cost.update_xaxes(dtick=2)
    fig_hour_cost.update_layout(margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_hour_cost, use_container_width=True)

by_tariff = selected.groupby('tariff_zone', as_index=False)[['energy_kwh', 'cost']].sum()
by_tariff = by_tariff.rename(columns={
    'tariff_zone': 'Тарифная зона',
    'energy_kwh': 'Расход, кВт·ч',
    'cost': 'Стоимость, ₽',
})

t_left, t_right = st.columns([1.2, 1])
with t_left:
    show_table(by_tariff)
with t_right:
    hour_totals = selected.groupby('hour', as_index=False)[['energy_kwh', 'cost']].sum()
    top_idx = hour_totals['cost'].idxmax()
    top_hour = int(hour_totals.loc[top_idx, 'hour'])
    next_hour = (top_hour + 1) % 24
    top_cost = hour_totals.loc[top_idx, 'cost']
    top_kwh = hour_totals.loc[top_idx, 'energy_kwh']
    with st.container(border=True):
        st.markdown('**Самый дорогой час суток**')
        st.markdown(f'### {top_hour:02d}:00 – {next_hour:02d}:00 ({top_cost:.2f} ₽)')
        st.caption(f'Расход за этот час по всем выбранным дням: {top_kwh:.2f} кВт·ч.')

with st.expander('Таблица расхода и стоимости за каждый час суток (00:00–23:00)'):
    hour_table = by_hour.copy()
    hour_table['Час'] = hour_table['hour'].apply(lambda h: f'{h:02d}:00–{(h + 1) % 24:02d}:00')
    hour_table = hour_table[['Час', 'tariff_zone', 'energy_kwh', 'cost']].rename(columns={
        'tariff_zone': 'Тариф',
        'energy_kwh': 'Расход, кВт·ч',
        'cost': 'Стоимость, ₽',
    })
    show_table(hour_table)

# ------------------------------------------------------------------------------
# ШАГ 8. РАСХОД ПО ПРИБОРАМ
# ------------------------------------------------------------------------------
st.header('Расход по приборам')

by_device = selected.groupby('name', as_index=False).agg(
    energy=('energy_kwh', 'sum'),
    cost=('cost', 'sum'),
    peak=('power_kw', 'max'),
).sort_values('energy', ascending=False)

dev_left, dev_right = st.columns([1.15, 1])
with dev_left:
    fig_device = px.bar(
        by_device,
        x='energy',
        y='name',
        orientation='h',
        color_discrete_sequence=[BLUE],
        labels={'energy': 'кВт·ч', 'name': 'Прибор'},
    )
    fig_device.update_layout(yaxis={'categoryorder': 'total ascending'}, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_device, use_container_width=True)

with dev_right:
    by_device_table = by_device.rename(columns={
        'name': 'Прибор',
        'energy': 'Расход, кВт·ч',
        'cost': 'Стоимость, ₽',
        'peak': 'Макс., кВт',
    })
    show_table(by_device_table)

# ------------------------------------------------------------------------------
# ШАГ 9. САМОСТОЯТЕЛЬНЫЙ ПОИСК АНОМАЛИЙ, ГРАФИК МОЩНОСТИ И ФОНОВЫЙ РАСХОД
# ------------------------------------------------------------------------------
st.header('Пиковая мощность, автопоиск аномалий и фоновый расход')

hourly = selected.groupby('timestamp', as_index=False)['power_kw'].sum()

mean_power = hourly['power_kw'].mean()
std_power = hourly['power_kw'].std()
if pd.isna(std_power):
    std_power = 0.0
anomaly_threshold = mean_power + 2 * std_power

overloaded_devices = selected[selected['power_kw'] > selected['rated_kw']].copy()
overload_timestamps = set(overloaded_devices['timestamp'])

hourly['is_anomaly'] = (hourly['power_kw'] > anomaly_threshold) | (hourly['timestamp'].isin(overload_timestamps))
anomaly_points = hourly[hourly['is_anomaly']]

peak_col, standby_col = st.columns([1.35, 1])

with peak_col:
    peak_row = hourly.loc[hourly['power_kw'].idxmax()]
    pm1, pm2 = st.columns(2)
    pm1.metric(
        'Максимальная мощность',
        f"{peak_row['power_kw']:.2f} кВт",
        f"{peak_row['timestamp']:%d.%m.%Y %H:%M}",
        delta_color='off',
    )
    pm2.metric(
        'Найдено скачков алгоритмом',
        f"{len(anomaly_points)} ч.",
        f"порог > {anomaly_threshold:.2f} кВт",
        delta_color='off',
    )

    fig_peak = px.line(
        hourly,
        x='timestamp',
        y='power_kw',
        color_discrete_sequence=[BLUE],
        labels={'timestamp': 'Дата и время', 'power_kw': 'Суммарная мощность, кВт'},
    )

    fig_peak.add_hline(
        y=anomaly_threshold,
        line_dash='dash',
        line_color='#dc2626',
        annotation_text=f'Порог аномалии: {anomaly_threshold:.2f} кВт',
        annotation_position='top left',
    )

    if not anomaly_points.empty:
        fig_peak.add_scatter(
            x=anomaly_points['timestamp'],
            y=anomaly_points['power_kw'],
            mode='markers',
            name='Аномальный скачок',
            marker=dict(color='#dc2626', size=10, line=dict(color='white', width=1.5)),
        )

    fig_peak.update_xaxes(tickformat='%d.%m.%Y\n%H:%M')
    fig_peak.update_layout(margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation='h', y=1.12))
    st.plotly_chart(fig_peak, use_container_width=True)

with standby_col:
    standby = selected[selected['state'].str.lower() == 'ожидание']
    st.metric(
        'Фоновое потребление (Ожидание)',
        f"{standby['energy_kwh'].sum():.2f} кВт·ч",
        f"{standby['cost'].sum():.2f} ₽ за период",
        delta_color='off',
    )
    if not standby.empty:
        standby_table = standby.groupby('name', as_index=False)[['energy_kwh', 'cost']].sum()
        standby_table = standby_table.sort_values('energy_kwh', ascending=False).rename(columns={
            'name': 'Прибор',
            'energy_kwh': 'Расход, кВт·ч',
            'cost': 'Стоимость, ₽',
        })
        show_table(standby_table)
    else:
        st.info('В выбранном периоде нет записей в режиме ожидания.')

with st.expander(
    f'🔎 Подробности автопоиска аномалий: {len(anomaly_points)} пиковых часов и '
    f'{len(overloaded_devices)} перегрузок приборов'
):
    st.write(
        f'Алгоритм **не использует** готовые отметки из CSV. Он проверяет два правила:\n'
        f'1. **Статистический скачок:** суммарная мощность квартиры превышает '
        f'`среднее ({mean_power:.2f}) + 2 × σ ({std_power:.2f}) = {anomaly_threshold:.2f} кВт`.\n'
        f'2. **Перегрузка прибора:** мощность отдельного прибора превышает его номинал `rated_kw` из JSON.'
    )
    if not overloaded_devices.empty:
        st.markdown('**Перегрузки выше паспортного номинала (`power_kw > rated_kw`):**')
        ov_table = overloaded_devices[['timestamp', 'name', 'power_kw', 'rated_kw', 'cost']].copy()
        ov_table['timestamp'] = ov_table['timestamp'].dt.strftime('%d.%m.%Y %H:%M')
        ov_table = ov_table.rename(columns={
            'timestamp': 'Дата и время',
            'name': 'Прибор',
            'power_kw': 'Факт, кВт',
            'rated_kw': 'Номинал, кВт',
            'cost': 'Стоимость, ₽',
        })
        show_table(ov_table)

# ------------------------------------------------------------------------------
# ШАГ 10. УМНЫЙ СОВЕТНИК — СИМУЛЯТОР ЭКОНОМИИ (В РУБЛЯХ И В КВТ·Ч)
# ------------------------------------------------------------------------------
st.header('💡 Умный советник по экономии')

tariff_diff = day_rate - night_rate

climate_active = selected[
    selected['device_id'].isin(['DEV-01', 'DEV-02'])
    & (selected['state'].str.lower() != 'ожидание')
]
eco_ratio = 0.15
eco_kwh_base = climate_active['energy_kwh'].sum() * eco_ratio
eco_rub_base = climate_active['cost'].sum() * eco_ratio

shiftable_day = selected[
    (selected['shiftable'] == True)
    & (selected['tariff_zone'] == 'День')
    & (selected['state'].str.lower() != 'ожидание')
]

standby_off = standby[standby['device_id'] != 'DEV-04']
standby_off_kwh = standby_off['energy_kwh'].sum()
standby_off_rub = standby_off['cost'].sum()

sim_left, sim_right = st.columns([1.15, 1])

chosen_saving_rub = 0.0
chosen_saving_kwh = 0.0

with sim_left:
    with st.container(border=True):
        st.markdown('**Симулятор экономии — выберите шаги, которые готовы применить:**')

        use_eco = False
        if eco_kwh_base > 0:
            use_eco = st.checkbox(
                f'Эко-режим котла и кондиционера (−15% работы: −{eco_kwh_base:.2f} кВт·ч, −{eco_rub_base:.2f} ₽)',
                value=True,
                key='sim_eco',
            )
            if use_eco:
                chosen_saving_kwh += eco_kwh_base
                chosen_saving_rub += eco_rub_base

        if standby_off_rub > 0:
            if st.checkbox(
                f'Отключать режим ожидания без холодильника (−{standby_off_kwh:.2f} кВт·ч, −{standby_off_rub:.2f} ₽)',
                value=True,
                key='sim_standby',
            ):
                chosen_saving_kwh += standby_off_kwh
                chosen_saving_rub += standby_off_rub

        shift_by_dev = shiftable_day.groupby(['device_id', 'name'], as_index=False)['energy_kwh'].sum()
        shift_by_dev = shift_by_dev.sort_values('energy_kwh', ascending=False)

        if not shift_by_dev.empty:
            for _, row in shift_by_dev.iterrows():
                factor = (1.0 - eco_ratio) if (use_eco and row['device_id'] in ['DEV-01', 'DEV-02']) else 1.0
                dev_save_rub = row['energy_kwh'] * factor * tariff_diff
                label = f"Перенести на ночь: {row['name']} (−{dev_save_rub:.2f} ₽, тарифная выгода)"
                if st.checkbox(label, value=True, key=f"sim_{row['device_id']}"):
                    chosen_saving_rub += dev_save_rub

        st.caption(
            'Честный расчёт: перенос на ночной тариф экономит деньги (₽), а отключение ожидания '
            'и эко-режим экономят и энергию (кВт·ч), и деньги (₽).'
        )

with sim_right:
    month_saving_rub = chosen_saving_rub / period_days * 30
    month_saving_kwh = chosen_saving_kwh / period_days * 30
    new_cost = max(0.0, period_cost - chosen_saving_rub)
    new_energy = max(0.0, period_energy - chosen_saving_kwh)
    save_rub_pct = (chosen_saving_rub / period_cost * 100) if period_cost > 0 else 0
    save_kwh_pct = (chosen_saving_kwh / period_energy * 100) if period_energy > 0 else 0

    m1, m2 = st.columns(2)
    m1.metric('Экономия в рублях', f'{chosen_saving_rub:.2f} ₽', f'−{save_rub_pct:.1f}% (~{month_saving_rub:.0f} ₽/мес)', delta_color='off')
    m2.metric('Экономия в кВт·ч', f'{chosen_saving_kwh:.2f} кВт·ч', f'−{save_kwh_pct:.1f}% (~{month_saving_kwh:.1f} кВт·ч/мес)', delta_color='off')

    m3, m4 = st.columns(2)
    m3.metric('Новый счёт за период', f'{new_cost:.2f} ₽', f'вместо {period_cost:.2f} ₽', delta_color='off')
    m4.metric('Новый расход за период', f'{new_energy:.2f} кВт·ч', f'вместо {period_energy:.2f} кВт·ч', delta_color='off')

st.subheader('План действий для абонента')
card1, card2, card3 = st.columns(3)

with card1:
    with st.container(border=True):
        st.markdown('#### 🌙 1. Перенос на ночной тариф')
        if not shift_by_dev.empty:
            top_row = shift_by_dev.iloc[0]
            top_save = top_row['energy_kwh'] * tariff_diff
            st.write(
                f"Главный резерв — **{top_row['name']}**: перенос активной работы "
                f"в зону 23:00–07:00 снизит счёт до **{top_save:.2f} ₽** за период "
                f"(разница тарифа **{tariff_diff:.2f} ₽/кВт·ч**)."
            )
        else:
            st.write('Сейчас переносимые приборы не работают в дорогой дневной зоне.')

with card2:
    with st.container(border=True):
        st.markdown('#### 🔌 2. Эко-режим и фоновый расход')
        st.write(
            f"Оптимизация работы котла/кондиционера (−15%) и отключение ожидания "
            f"(ПК, освещение, без холодильника) сэкономят **{eco_kwh_base + standby_off_kwh:.2f} кВт·ч** "
            f"за период и приблизят расход к лимиту **{limit:.0f} кВт·ч/мес.**"
        )

with card3:
    with st.container(border=True):
        st.markdown('#### ⚡ 3. Устранение скачков мощности')
        st.write(
            f"Алгоритм обнаружил **{len(anomaly_points)}** аномальных часов выше порога "
            f"**{anomaly_threshold:.2f} кВт** (максимум **{peak_row['power_kw']:.2f} кВт** "
            f"{peak_row['timestamp']:%d.%m.%Y %H:%M}). Разносите запуск мощных приборов по времени."
        )

# ------------------------------------------------------------------------------
# ШАГ 11. ПРОВЕРКА ДАННЫХ И ЭКСПОРТ
# ------------------------------------------------------------------------------
with st.expander('Проверка данных и экспорт'):
    st.write(f'Файл показаний: `{csv_source_name}` · Файл приборов: `{json_source_name}`')
    st.write(f"Записей в анализе: **{len(data)}** · Приборов: **{data['device_id'].nunique()}**")
    csv_bytes = data.to_csv(index=False).encode('utf-8-sig')
    st.download_button(
        'Скачать обработанный CSV',
        data=csv_bytes,
        file_name='killwatt_data.csv',
        mime='text/csv',
    )