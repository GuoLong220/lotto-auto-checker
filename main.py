import os
from datetime import datetime
import requests
import json
import re
import html
import random
import logging
import line_bot

from dotenv import load_dotenv
load_dotenv()

os_path = os.getenv('os_path')
my_number = list(map(int, os.getenv('my_number').split(',')))

os.chdir(os_path)
logging.basicConfig(filename='app.log', level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

eggs_list = ["雞蛋", "鴨蛋", "鵝蛋", "鵪鶉蛋", "鸚鵡蛋", "鴕鳥蛋", "鴿子蛋", "鷹蛋", "鵰蛋", "天鵝蛋", "火雞蛋", "孔雀蛋", "龍蛋"]

today_month = datetime.today().strftime('%Y-%m')
today = datetime.today().strftime('%Y-%m-%d')

def dumpJson(data):
    with open(file_path, 'w') as file:
        json.dump(data, file)

HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; lotto-auto-checker)'}
# 台彩官方 API (api.taiwanlottery.com) 自 2026-12-02 起對海外/雲端 IP 回 403，改抓 pilio 樂透彩幸運發財網
NUMBERS_URL = 'https://www.pilio.idv.tw/ltobig/list.asp'
PRIZE_URL = 'https://www.pilio.idv.tw/ltobig/ltobig_lastest_result.asp'
PRIZE_NAMES = {
    '頭獎': 'jackpotAssign', '貳獎': 'secondAssign', '參獎': 'thirdAssign', '肆獎': 'fourthAssign',
    '伍獎': 'fifthAssign', '陸獎': 'sixthAssign', '柒獎': 'seventhAssign', '普獎': 'normalAssign',
}

def fetch_html(url):
    result = requests.get(url, headers=HEADERS, timeout=30)
    result.raise_for_status()
    result.encoding = 'utf-8'
    return result.text

def html_to_text(raw):
    raw = re.sub(r'(?s)<script.*?</script>|<style.*?</style>', ' ', raw)
    text = html.unescape(re.sub(r'<[^>]+>', ' ', raw))
    return re.sub(r'\s+', ' ', text)

def fetch_today_numbers():
    # 列表格式: <td class="date-cell">12/08<br>26(二)</td> <td class="number-cell">07, 12, ...</td> <td class="bonus-cell">33</td>
    raw = fetch_html(NUMBERS_URL)
    date_key = datetime.today().strftime('%m/%d') + r'\s*<br>\s*' + datetime.today().strftime('%y')
    m = re.search(
        r'date-cell">\s*' + date_key + r'.*?number-cell">(.*?)</td>.*?bonus-cell">\s*(\d+)\s*<',
        raw, re.S)
    if not m:
        return None
    numbers = [int(n) for n in re.findall(r'\d+', html.unescape(m.group(1)).replace('\xa0', ' '))]
    if len(numbers) != 6:
        raise ValueError(f'開獎號碼解析失敗: {numbers}')
    return numbers, int(m.group(2))

def fetch_today_prizes():
    # 文字格式: 2026/12/08 - 大樂透獎金分配表 獎項 每注中獎獎金 中獎注數 頭獎 0 0 貳獎 0 0 參獎 79,766 25 ...
    text = html_to_text(fetch_html(PRIZE_URL))
    m = re.search(re.escape(datetime.today().strftime('%Y/%m/%d')) + r' - 大樂透獎金分配表(.*?)普獎\s+([\d,]+)', text)
    if not m:
        return None
    block = m.group(1) + '普獎 ' + m.group(2)
    prizes = {}
    for name, key in PRIZE_NAMES.items():
        pm = re.search(name + r'\s+([\d,]+)', block)
        prizes[key] = int(pm.group(1).replace(',', '')) if pm else 0
    return prizes

def main():
    drawn = fetch_today_numbers()
    prizes = fetch_today_prizes() if drawn else None
    if not drawn or not prizes:
        # 21:30 公告獎號、22:00 公告獎金，兩者都有才算完成，否則下一輪 cron 再試
        raise ValueError('尚未取得開獎')

    lottery = {'drawNumberSize': drawn[0], 'special-number': drawn[1]}
    lottery.update(prizes)
    lotto649Res = {today: lottery}

    lottoAssign = {
        '6_0': 'jackpotAssign',
        '5_1': 'secondAssign',
        '5_0': 'thirdAssign',
        '4_1': 'fourthAssign',
        '4_0': 'fifthAssign',
        '3_1': 'sixthAssign',
        '2_1': 'seventhAssign',
        '3_0': 'normalAssign',
    }

    special_number = 0
    try:
        today_nub_info = lotto649Res[today]
    except:
        raise ValueError('尚未取得開獎')
    if today_nub_info['special-number'] in my_number:
        special_number = 1
        my_number.remove(today_nub_info['special-number'])
    numbers = [num for num in my_number if num in today_nub_info['drawNumberSize']]
    RedeemPrize = f"{len(numbers)}_{special_number}"
    Prize = lottoAssign.get(RedeemPrize, 'notPrize')
    prizeAssign = lotto649Res[today].get(Prize, 0)

    text = f"今日 {today} 大樂透\n開獎號碼: \n\t{today_nub_info['drawNumberSize']} \n特別號: \n\t{[today_nub_info['special-number']]}\n\
    我們中獎的號碼: {numbers if numbers else random.choice(eggs_list)}\n\
    我們中獎的金額: {prizeAssign if prizeAssign != 0 else random.choice(eggs_list)}"
    
    line_bot.bot(text)

if __name__ == "__main__":
    file_path = 'status.json'
    if not os.path.exists(file_path):
        dumpJson({})

    status = True
    try:
        status_load = json.load(open(file_path,'r'))
        status = False if status_load[today] == 'done' else True
        logging.info(f'{today} Today has Successfully fetched lottery numbers')
    except:
        pass
    
    if status:
        try:
            main()
            dumpJson({today:'done'})
            logging.info('Successfully fetched lottery numbers')
        except Exception as error:
            dumpJson({today:'error'})
            logging.error(f'Error fetching lottery numbers: {error}')
