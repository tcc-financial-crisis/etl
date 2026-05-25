import os
import pandas as pd
import requests as req
from io import StringIO
import boto3
import datetime

s3 = boto3.client('s3')
datasets = {
    'credit_spread':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=AAA10Y&scale=left&cosd=1983-01-03&coed=2026-05-19&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Daily&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1983-01-03',
    'industrial_production':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=INDPRO&scale=left&cosd=1919-01-01&coed=2026-04-01&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Monthly&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1919-01-01',
    'price_index':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=CPIAUCSL&scale=left&cosd=1947-01-01&coed=2026-04-01&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Monthly&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1947-01-01',
    'real_interest':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=REAINTRATREARAT10Y&scale=left&cosd=1982-01-01&coed=2026-05-01&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Monthly&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1982-01-01',
    'volatility_index':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=VIXCLS&scale=left&cosd=1990-01-02&coed=2026-05-19&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Daily%2C%20Close&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1990-01-02',
    'yield_curve_slope':'https://fred.stlouisfed.org/graph/fredgraph.csv?bgcolor=%23ebf3fb&chart_type=line&drp=0&fo=open%20sans&graph_bgcolor=%23ffffff&height=450&mode=fred&recession_bars=on&txtcolor=%23444444&ts=12&tts=12&width=1320&nt=0&thu=0&trc=0&show_legend=yes&show_axis_titles=yes&show_tooltip=yes&id=T10Y2Y&scale=left&cosd=1976-06-01&coed=2026-05-20&line_color=%230073e6&link_values=false&line_style=solid&mark_type=none&mw=3&lw=3&ost=-99999&oet=99999&mma=0&fml=a&fq=Daily&fam=avg&fgst=lin&fgsnd=2020-02-01&line_index=1&transformation=lin&vintage_date=2026-05-20&revision_date=2026-05-20&nd=1976-06-01',
}

os.makedirs('./app/data', exist_ok=True)
os.makedirs('./app/data/raw', exist_ok=True)
os.makedirs('./app/data/trusted', exist_ok=True)
os.makedirs('./app/data/processed', exist_ok=True)
daily_series = [
    'credit_spread',
    'volatility_index',
    'yield_curve_slope'
]

monthly_series = [
    'industrial_production',
    'price_index',
    'real_interest'
]


def etl():
    for dataset, url in datasets.items():
        filename = f'{dataset}.parquet'
        res = req.get(url)
        df = pd.read_csv(StringIO(res.text), sep=',')

        with open(f'./app/data/raw/{filename}', 'wb') as f:
            f.write(df.to_parquet(index=False))

        # bucket_name = os.getenv('RAW_BUCKET')
        # s3.upload_file(f'./app/data/raw/{filename}', bucket_name, f'raw/{(datetime.datetime.now()-datetime.timedelta(hours=3)).strftime('%Y-%m-%d')}/{filename}')
            

        df.columns = ['date', dataset]
        df['date'] = pd.to_datetime(df['date'])

        df[dataset] = pd.to_numeric(df[dataset], errors='coerce')

        df = df.sort_values('date')

        df[dataset] = df[dataset].ffill()

        if dataset in daily_series:
            df = (
                df
                .set_index('date')
                .resample('MS')
                .mean()
                .reset_index()
            )

        if dataset == 'yield_curve_slope':
            df['yield_curve_slope_diff'] = df[dataset].diff(1)

        elif dataset == 'volatility_index':
            df['volatility_index_mom'] = df[dataset].pct_change(1)

        elif dataset == 'credit_spread':
            df['credit_spread_diff'] = df[dataset].diff(1)

        elif dataset == 'real_interest':
            df['real_interest_diff'] = df[dataset].diff(1)

        elif dataset == 'price_index':
            df['inflation_mom'] = df[dataset].pct_change(1)
            df['inflation_yoy'] = df[dataset].pct_change(12)

        elif dataset == 'industrial_production':
            df['industrial_production_mom'] = df[dataset].pct_change(1)
            df['industrial_production_yoy'] = df[dataset].pct_change(12)

        if dataset in monthly_series:
            cols_to_shift = [c for c in df.columns if c != 'date']
            df[cols_to_shift] = df[cols_to_shift].shift(1)

        df = df.dropna().reset_index(drop=True)

        df.to_parquet(f'./app/data/trusted/{filename}', index=False)
        # s3.upload_file(f'./app/data/trusted/{filename}', os.getenv('TRUSTED_BUCKET'), f'trusted/{(datetime.datetime.now()-datetime.timedelta(hours=3)).strftime('%Y-%m-%d')}/{filename}')
        
def merge():
    path_trusted = './app/data/trusted/'
    df = pd.DataFrame()
    for filename in [
        'credit_spread',
        'industrial_production',
        'price_index',
        'real_interest',
        'volatility_index',
        'yield_curve_slope']:
        df_aux = pd.read_parquet(f'{path_trusted}{filename}.parquet')
        df_aux['date'] = pd.to_datetime(df_aux['date'])
        df_aux = df_aux.set_index('date')
        df = pd.concat([df, df_aux], axis=1)
    df.dropna(inplace=True)
    df.to_parquet('./app/data/processed/dataset.parquet', index=False)
    # s3.upload_file(f'./app/data/processed/{filename}', os.getenv('TRUSTED_BUCKET'), f'trusted/{(datetime.datetime.now()-datetime.timedelta(hours=3)).strftime('%Y-%m-%d')}/{filename}')
    # df.to_parquet('dataset.csv')