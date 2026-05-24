'''
将装饰专业的excel转为sqlite数据库 

数据库位置 deni/db
定额库位置 deni/data/定额库.xlsx 

1.构建sql库表结构  
    - 库 quotalib.db 
        - 表  decorate_index  
            - 唯一索引序号 idx TEXT NOT NULL
            - 专业 profession TEXT NOT NULL
            - 项目名称 name TEXT NOT NULL
            - 项目特征 feature TEXT NOT NULL
            - 计量单位 unit TEXT NOT NULL
            - 工程量 quantity REAL NOT NULL
            - 其他注释 note TEXT NOT NULL
        - 表  decorate_price  
            - 唯一索引序号 idx TEXT NOT NULL
            - 品牌 brand TEXT NOT NULL
            - 国家 country TEXT NOT NULL
            - 价格 price REAL NOT NULL
            - 注释 note TEXT NOT NULL
        - 表  decorate_cost 
            - 唯一索引序号 idx TEXT NOT NULL
            - 国家 country TEXT NOT NULL
            - 人工费 labor_cost REAL NOT NULL
            - 反倾销费 anti_dumping_cost REAL NOT NULL
            - 海运费 shipping_cost REAL NOT NULL
            - 关税标准费 tariff_cost REAL NOT NULL
            - 其他注释 note TEXT NOT NULL

2.使用逐行扫描的方式，将excel中的数据逐行扫描，并插入到sqlite数据库中。
'''
# 项目根目录
from pathlib import Path
ROOT_DIR = Path(__file__).parent.parent

# 导入路径
import sys 
sys.path.append(str(ROOT_DIR))

# 数据库
import sqlite3
db_path = ROOT_DIR / 'db' / 'quotalib.db'
build_decorate_index_sql = '''
    CREATE TABLE IF NOT EXISTS decorate_index (
        idx TEXT NOT NULL,
        profession TEXT,
        name TEXT,
        feature TEXT,
        unit TEXT,
        quantity REAL,
        note TEXT,
        PRIMARY KEY (idx)
    );
'''
build_decorate_price_sql = '''
    CREATE TABLE IF NOT EXISTS decorate_price (
        idx TEXT NOT NULL,
        brand TEXT,
        country TEXT,
        price REAL,
        note TEXT,
        PRIMARY KEY (idx,brand,country)
    );
'''
build_decorate_cost_sql = '''
    CREATE TABLE IF NOT EXISTS decorate_cost (
        idx TEXT NOT NULL,
        country TEXT,
        labor_cost REAL,
        anti_dumping_cost REAL,
        shipping_cost REAL,
        tariff_cost REAL,
        note TEXT,
        PRIMARY KEY (idx,country)
    );
'''

with sqlite3.connect(db_path) as conn:
    cursor = conn.cursor()
    cursor.execute(build_decorate_index_sql)
    cursor.execute(build_decorate_price_sql)
    cursor.execute(build_decorate_cost_sql)
    conn.commit()

