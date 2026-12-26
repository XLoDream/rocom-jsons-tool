"""洛克王国：世界 数据抓取与转换脚本。

抓取内容：
- 精灵果实图鉴（wiki.biligame.com）
- 精灵图鉴（wiki.biligame.com 的 Module:PetData/Core）
- 远行商人数据（rocokingdomworld.org API）
"""

import copy
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
FRUITS_FILE = ROOT / 'fruits.json'
POKEMON_FILE = ROOT / 'pokemon.json'
LIVE_FILE = ROOT / 'live.json'
RAW_FILE = ROOT / 'raw.json'

FRUITS_URL = 'https://wiki.biligame.com/rocom/精灵果实图鉴'
POKEMON_MODULE_URL = 'https://wiki.biligame.com/rocom/index.php?title=Module:PetData/Core&action=raw'
API_URL = 'https://rocokingdomworld.org/api/merchant/live'

WIKI_BASE_URL = 'https://wiki.biligame.com'
IMAGE_BASE_URL = 'https://static.gamecenter.qq.com/xgame/roco-kingdom/compendium/a/i/'

REQUEST_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    ),
    'Accept-Language': 'zh-CN,zh;q=0.9',
}
REQUEST_TIMEOUT = (10, 30)
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0

BEIJING_TZ = timezone(timedelta(hours=8))

ROUND_SCHEDULE = {
    1: {'start': '08:05:00', 'end': '11:55:00'},
    2: {'start': '12:05:00', 'end': '15:55:00'},
    3: {'start': '16:05:00', 'end': '19:55:00'},
    4: {'start': '20:05:00', 'end': '23:55:00'},
}

logger = logging.getLogger('rocom')
_session = requests.Session()
_session.headers.update(REQUEST_HEADERS)


def http_get(url, **kwargs):
    """带超时与重试的 GET 请求，失败时抛出异常。"""
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = _session.get(url, timeout=REQUEST_TIMEOUT, **kwargs)
            if response.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(
                    f'HTTP {response.status_code}', response=response
                )
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** (attempt - 1))
                logger.warning(
                    '请求失败（第 %d/%d 次）: %s - %s，%.0f 秒后重试',
                    attempt, MAX_RETRIES, url, exc, delay,
                )
                time.sleep(delay)
    raise RuntimeError(f'请求失败: {url} - {last_error}')


def http_get_text(url):
    response = http_get(url)
    response.encoding = 'utf-8'
    return response.text


def write_json(path, data):
    """原子写入 JSON，内容未变化时跳过写入。"""
    text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if path.exists():
        try:
            if path.read_text(encoding='utf-8') == text:
                logger.info('%s 内容无变化，跳过写入', path.name)
                return False
        except OSError:
            pass
    tmp_path = path.with_name(path.name + '.tmp')
    tmp_path.write_text(text, encoding='utf-8')
    os.replace(tmp_path, path)
    logger.info('已写入 %s', path.name)
    return True


def scrape_fruits():
    """爬取精灵果实图鉴数据。"""
    logger.info('正在抓取果实数据: %s', FRUITS_URL)
    soup = BeautifulSoup(http_get_text(FRUITS_URL), 'html.parser')

    fruits = []
    seen = set()
    missing_image = 0
    for div in soup.find_all('div', class_='divsort'):
        name_tag = div.find('p', class_='rocom_prop_name')
        if not name_tag:
            continue
        name = name_tag.get_text(strip=True)
        if not name or name in seen:
            continue

        image_url = ''
        img_tag = div.find('img', class_='rocom_prop_icon')
        if img_tag:
            src = (img_tag.get('src') or img_tag.get('data-src') or '').strip()
            if src.startswith('//'):
                src = 'https:' + src
            elif src.startswith('/'):
                src = WIKI_BASE_URL + src
            image_url = src
        if not image_url:
            missing_image += 1

        seen.add(name)
        fruits.append({'name': name, 'image_url': image_url})

    if not fruits:
        raise ValueError('未解析到任何果实数据，页面结构可能已变化')
    logger.info(
        '果实数据抓取完成，共 %d 条（其中 %d 条暂无图片）',
        len(fruits), missing_image,
    )
    return fruits


class LuaLiteralParser:
    """解析 Lua 表字面量（支持字符串、数字、布尔、nil 与嵌套表）。"""

    _NUMBER_RE = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')
    _IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

    def __init__(self, text):
        self.text = text
        self.pos = 0

    def parse(self):
        self._skip_ignored()
        if self.text.startswith('return', self.pos):
            self.pos += len('return')
            self._skip_ignored()
        value = self._parse_value()
        self._skip_ignored()
        if self.pos != len(self.text):
            raise ValueError(f'Lua 数据末尾存在无法解析的内容（位置 {self.pos}）')
        return value

    def _skip_ignored(self):
        text = self.text
        length = len(text)
        while self.pos < length:
            ch = text[self.pos]
            if ch.isspace():
                self.pos += 1
            elif text.startswith('--', self.pos):
                self.pos += 2
                if text.startswith('[[', self.pos):
                    end = text.find(']]', self.pos + 2)
                    self.pos = length if end == -1 else end + 2
                else:
                    end = text.find('\n', self.pos)
                    self.pos = length if end == -1 else end + 1
            else:
                break

    def _parse_value(self):
        self._skip_ignored()
        if self.pos >= len(self.text):
            raise ValueError('Lua 数据意外结束')
        ch = self.text[self.pos]
        if ch == '{':
            return self._parse_table()
        if ch in '"\'':
            return self._parse_string()
        if ch == '-' or ch.isdigit():
            return self._parse_number()
        match = self._IDENT_RE.match(self.text, self.pos)
        if match:
            ident = match.group(0)
            self.pos = match.end()
            if ident == 'true':
                return True
            if ident == 'false':
                return False
            if ident == 'nil':
                return None
            raise ValueError(f'不支持的 Lua 标识符 {ident}（位置 {self.pos}）')
        raise ValueError(f'无法解析的字符 {ch!r}（位置 {self.pos}）')

    def _parse_string(self):
        text = self.text
        quote = text[self.pos]
        self.pos += 1
        chars = []
        length = len(text)
        simple_escapes = {
            'n': '\n', 't': '\t', 'r': '\r', 'a': '\a', 'b': '\b',
            'f': '\f', 'v': '\v', '\\': '\\', '"': '"', "'": "'",
            '\n': '\n',
        }
        while self.pos < length:
            ch = text[self.pos]
            self.pos += 1
            if ch == quote:
                return ''.join(chars)
            if ch != '\\':
                chars.append(ch)
                continue
            if self.pos >= length:
                break
            esc = text[self.pos]
            self.pos += 1
            if esc in simple_escapes:
                chars.append(simple_escapes[esc])
            elif esc == 'u' and self.pos < length and text[self.pos] == '{':
                end = text.find('}', self.pos)
                if end == -1:
                    raise ValueError('Lua 字符串 \\u 转义缺少右花括号')
                chars.append(chr(int(text[self.pos + 1:end], 16)))
                self.pos = end + 1
            elif esc.isdigit():
                digits = esc
                for _ in range(2):
                    if self.pos < length and text[self.pos].isdigit():
                        digits += text[self.pos]
                        self.pos += 1
                chars.append(chr(int(digits)))
            else:
                chars.append(esc)
        raise ValueError('Lua 字符串未闭合')

    def _parse_number(self):
        match = self._NUMBER_RE.match(self.text, self.pos)
        if not match:
            raise ValueError(f'无法解析的数字（位置 {self.pos}）')
        self.pos = match.end()
        raw = match.group(0)
        if '.' in raw or 'e' in raw or 'E' in raw:
            return float(raw)
        return int(raw)

    def _parse_table(self):
        self.pos += 1  # 跳过 '{'
        items = []
        mapping = {}
        while True:
            self._skip_ignored()
            if self.pos >= len(self.text):
                raise ValueError('Lua 表未闭合')
            if self.text[self.pos] == '}':
                self.pos += 1
                break

            if self.text[self.pos] == '[':
                self.pos += 1
                key = self._parse_value()
                self._skip_ignored()
                if self.pos >= len(self.text) or self.text[self.pos] != ']':
                    raise ValueError(f'Lua 表键缺少右方括号（位置 {self.pos}）')
                self.pos += 1
                self._skip_ignored()
                if self.pos >= len(self.text) or self.text[self.pos] != '=':
                    raise ValueError(f'Lua 表键缺少等号（位置 {self.pos}）')
                self.pos += 1
                mapping[key] = self._parse_value()
            elif self._IDENT_RE.match(self.text, self.pos):
                start = self.pos
                ident = self._IDENT_RE.match(self.text, self.pos).group(0)
                self.pos += len(ident)
                self._skip_ignored()
                if (
                    self.pos < len(self.text)
                    and self.text[self.pos] == '='
                    and not self.text.startswith('==', self.pos)
                ):
                    self.pos += 1
                    mapping[ident] = self._parse_value()
                else:
                    self.pos = start
                    items.append(self._parse_value())
            else:
                items.append(self._parse_value())

            self._skip_ignored()
            if self.pos < len(self.text) and self.text[self.pos] in ',;':
                self.pos += 1
            elif self.pos < len(self.text) and self.text[self.pos] == '}':
                continue
            else:
                raise ValueError(f'Lua 表元素之间缺少分隔符（位置 {self.pos}）')

        if items and mapping:
            for index, value in enumerate(items, 1):
                mapping[index] = value
            return mapping
        if mapping:
            return mapping
        return items


def scrape_pokemon():
    """爬取精灵图鉴数据。"""
    logger.info('正在抓取精灵数据: %s', POKEMON_MODULE_URL)
    raw_text = http_get_text(POKEMON_MODULE_URL)
    logger.info('成功获取原始数据，长度: %d 字符', len(raw_text))

    module_data = LuaLiteralParser(raw_text).parse()
    if not isinstance(module_data, dict):
        raise ValueError('精灵模块数据格式异常')

    pokemon = []
    for key, pet in module_data.items():
        if not (isinstance(key, str) and key.startswith('pet_') and isinstance(pet, dict)):
            continue

        name = str(pet.get('n') or pet.get('t') or pet.get('pn') or '').strip()
        if not name:
            continue

        is_shiny = bool(pet.get('hs'))
        image_info = pet.get('img') if isinstance(pet.get('img'), dict) else {}
        handbook_info = pet.get('hb') if isinstance(pet.get('hb'), dict) else {}
        image_id = str(image_info.get('il') or '')
        handbook_id = str(handbook_info.get('i') or '')

        try:
            rank = int(pet.get('sg'))
        except (TypeError, ValueError):
            rank = 0

        pet_num = 0
        if handbook_id.startswith('handbook_'):
            num_str = handbook_id[len('handbook_'):]
            if num_str.isdigit():
                pet_num = int(num_str)
        pet_code = str(pet_num).zfill(3)

        image_url = ''
        shiny_static_url = ''
        if handbook_id.startswith('handbook_'):
            clean_name = re.sub(r'[（(][^）)]*[）)]', '', name).strip()
            image_url = f'{IMAGE_BASE_URL}NO.{pet_code}_{clean_name}.png'
            if is_shiny:
                shiny_static_url = f'{IMAGE_BASE_URL}NO.{pet_code}_{clean_name}_shiny.png'

        pokemon.append({
            'id': pet_code,
            'name': name,
            'rank': rank,
            'image_url': image_url,
            'is_shiny': is_shiny,
            'image_id': image_id,
            'handbook_id': handbook_id,
            'shiny_static_url': shiny_static_url,
        })

    if not pokemon:
        raise ValueError('未解析到任何精灵数据，模块格式可能已变化')

    pokemon.sort(key=lambda item: int(item['id']) if item['id'].isdigit() else 0)
    shiny_count = sum(1 for item in pokemon if item['is_shiny'])
    logger.info(
        '精灵数据解析完成，共 %d 条，其中异色精灵 %d 个。',
        len(pokemon), shiny_count,
    )
    return pokemon


def fetch_live_data():
    logger.info('正在从 API 下载商人数据: %s', API_URL)
    try:
        live_data = http_get(API_URL, headers={'Accept': 'application/json'}).json()
    except ValueError as exc:
        raise ValueError(f'API 返回的不是合法 JSON: {exc}') from exc
    if not isinstance(live_data, dict) or not isinstance(live_data.get('rounds'), dict):
        raise ValueError('API 返回的数据结构异常')
    return live_data


def compute_round_times(date_str):
    round_times = {}
    for round_num, schedule in ROUND_SCHEDULE.items():
        start_dt = datetime.strptime(
            f"{date_str} {schedule['start']}", '%Y-%m-%d %H:%M:%S'
        ).replace(tzinfo=BEIJING_TZ)
        end_dt = datetime.strptime(
            f"{date_str} {schedule['end']}", '%Y-%m-%d %H:%M:%S'
        ).replace(tzinfo=BEIJING_TZ)
        round_times[round_num] = {
            'start_time': int(start_dt.timestamp() * 1000),
            'end_time': int(end_dt.timestamp() * 1000),
            'start_dt': start_dt,
            'end_dt': end_dt,
        }
    return round_times


def _resolve_date_str(live_data):
    for key in ('startedAtBeijing', 'nextRefreshBeijing', 'nextActiveBeijing'):
        value = live_data.get(key)
        if isinstance(value, str) and len(value) >= 10:
            date_part = value[:10]
            try:
                datetime.strptime(date_part, '%Y-%m-%d')
                return date_part
            except ValueError:
                continue
    return datetime.now(BEIJING_TZ).strftime('%Y-%m-%d')


def _copy_items_with_times(items, round_num, round_times):
    enriched = []
    if not isinstance(items, list):
        return enriched
    times = round_times[round_num]
    for item in items:
        if not isinstance(item, dict):
            continue
        copied = copy.deepcopy(item)
        copied['start_time'] = times['start_time']
        copied['end_time'] = times['end_time']
        copied['start_time_str'] = times['start_dt'].strftime('%Y-%m-%d %H:%M:%S')
        copied['end_time_str'] = times['end_dt'].strftime('%Y-%m-%d %H:%M:%S')
        enriched.append(copied)
    return enriched


def transform_to_raw_format(live_data):
    result = copy.deepcopy(live_data)
    date_str = _resolve_date_str(result)
    round_times = compute_round_times(date_str)
    raw_rounds = result.get('rounds') if isinstance(result.get('rounds'), dict) else {}

    all_items = []
    for round_num in ROUND_SCHEDULE:
        all_items.extend(
            _copy_items_with_times(raw_rounds.get(str(round_num), []), round_num, round_times)
        )

    try:
        current_round = int(result.get('round'))
    except (TypeError, ValueError):
        current_round = None
    if current_round in round_times:
        result['current_items'] = _copy_items_with_times(
            raw_rounds.get(str(current_round), []), current_round, round_times
        )
    else:
        result['current_items'] = []

    result.pop('rounds', None)
    result.pop('items', None)
    result['items'] = all_items
    return result


def download_and_transform():
    live_data = fetch_live_data()
    raw_data = transform_to_raw_format(live_data)
    write_json(LIVE_FILE, live_data)
    write_json(RAW_FILE, raw_data)
    logger.info(
        '商人数据更新完成：状态=%s，当前轮次=%s，全部物品=%d，当前轮次物品=%d',
        raw_data.get('status', 'unknown'),
        raw_data.get('round', 'unknown'),
        len(raw_data.get('items', [])),
        len(raw_data.get('current_items', [])),
    )


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
    )
    failures = []

    def run(name, action):
        try:
            action()
        except Exception as exc:
            logger.error('%s失败（相关文件保持原样）: %s: %s', name, type(exc).__name__, exc)
            failures.append(name)

    def update_fruits():
        write_json(FRUITS_FILE, scrape_fruits())

    def update_pokemon():
        write_json(POKEMON_FILE, scrape_pokemon())

    run('果实数据抓取', update_fruits)
    time.sleep(1)
    run('精灵数据抓取', update_pokemon)
    time.sleep(1)
    run('商人数据更新', download_and_transform)

    if failures:
        logger.error('以下任务失败: %s', '、'.join(failures))
        return 1
    logger.info('全部数据更新完成')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
