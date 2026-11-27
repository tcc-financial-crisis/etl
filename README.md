
    credit_spread (spread de credito): https://fred.stlouisfed.org/series/AAA10Y  
    industrial_production (producao industrial): https://fred.stlouisfed.org/series/INDPRO  
    price_index (indice de precos): https://fred.stlouisfed.org/series/CPIAUCSL  
    real_interest_rate (juros reais): https://fred.stlouisfed.org/series/REAINTRATREARAT10Y  
    volatility_index (indice de volatilidade): https://fred.stlouisfed.org/series/VIXCLS 
    yield_curve_slope (curva de juros): https://fred.stlouisfed.org/series/T10Y2Y 

 


## Variáveis de Frequência Diária

Estas três séries (`credit_spread`, `volatility_index`, `yield_curve_slope`) possuem frequência original diária e passam por um passo extra de **reamostragem para mensal** via média (`resample('MS').mean()`). Elas não recebem shift temporal.

---

### 1. `credit_spread`
**Série FRED:** AAA10Y — spread entre títulos corporativos AAA e Treasury de 10 anos

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | Coluna `date` → datetime; valores → numérico (`errors='coerce'`) |
| Ordenação | Ordenado por data crescente |
| Preenchimento | Forward fill (`ffill`) para dias sem cotação (feriados, fins de semana) |
| Reamostragem | Diário → Mensal pela **média do mês** (`resample('MS').mean()`) |
| Feature derivada | `credit_spread_diff` = `diff(1)` — variação absoluta mês a mês do spread |
| Limpeza final | `dropna()` para remover o primeiro mês sem diff |

---

### 2. `volatility_index`
**Série FRED:** VIXCLS — CBOE Volatility Index (VIX), fechamento diário

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Reamostragem | Diário → Mensal pela **média do mês** |
| Feature derivada | `volatility_index_mom` = `pct_change(1)` — variação percentual mês a mês do VIX |
| Limpeza final | `dropna()` |

---

### 3. `yield_curve_slope`
**Série FRED:** T10Y2Y — diferença entre Treasury 10 anos e 2 anos (spread da curva de juros)

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Reamostragem | Diário → Mensal pela **média do mês** |
| Feature derivada | `yield_curve_slope_diff` = `diff(1)` — variação absoluta mês a mês do spread da curva |
| Limpeza final | `dropna()` |

---

## Variáveis de Frequência Mensal

Estas três séries (`industrial_production`, `price_index`, `real_interest`) já chegam em frequência mensal. Elas recebem um **shift de 1 mês** antes de serem salvas, evitando *data leakage*: dados mensais do FRED são divulgados com atraso, portanto o valor de mês `t` só estaria disponível para o modelo no mês `t+1`.

---

### 4. `industrial_production`
**Série FRED:** INDPRO — Índice de Produção Industrial dos EUA

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Features derivadas | `industrial_production_mom` = `pct_change(1)` — variação mensal; `industrial_production_yoy` = `pct_change(12)` — variação anual |
| Shift temporal | `shift(1)` em todas as colunas de valor para simular disponibilidade real com 1 mês de atraso |
| Limpeza final | `dropna()` |

---

### 5. `price_index`
**Série FRED:** CPIAUCSL — Consumer Price Index (CPI), todos os consumidores urbanos

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Features derivadas | `inflation_mom` = `pct_change(1)` — inflação mensal; `inflation_yoy` = `pct_change(12)` — inflação acumulada em 12 meses |
| Shift temporal | `shift(1)` em todas as colunas de valor |
| Limpeza final | `dropna()` |

---

### 6. `real_interest`
**Série FRED:** REAINTRATREARAT10Y — Taxa de juros real de 10 anos

| Etapa | Tratamento |
|---|---|
| Ingestão | CSV via API FRED, salvo como CSV na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Feature derivada | `real_interest_diff` = `diff(1)` — variação absoluta mês a mês da taxa |
| Shift temporal | `shift(1)` em todas as colunas de valor |
| Limpeza final | `dropna()` |

---

## Variável-Alvo

**Fonte:** `data/crisis_events.csv` (versionado). Cada episódio tem uma linha de início (classe > 0) e uma de fechamento (classe 0). A última linha declara a cobertura **completa** até a data final do dataset — é isso que permite não preencher lacunas com `fillna(0)`.

| Classe | Descrição |
|---|---|
| 0 | Normal |
| 1 | Recessão moderada (US Recession/S&L 1990, COVID 2020) |
| 2 | Crise financeira severa (Crise Asiática 1997, Dotcom 2000, GFC 2007, Dívida Soberana Europeia 2010) |
| 3 | Choque inflacionário / ciclo de aperto monetário (2022) |

### Regra `v2-onset` (`app/targets.py`)

```
in_crisis(t) = crisis_class(t) > 0
onset(t)     = in_crisis(t) e não in_crisis(t-1)
target_h(t)  = 1 se existe onset em (t, t+h]
usable(t)    = não in_crisis(t) e t + h meses <= última data coberta
```

- `target_12m = 1` significa **"a crise começa nos próximos 12 meses"**, não "estou em crise".
- Meses dentro de um episódio saem do conjunto de modelagem; não são rotulados 0 ("estar em crise" não é evidência de "não vai haver crise").
- As últimas `h` linhas saem: não existe rótulo observável nelas, e forçar 0 fabricaria dado.
- `h_max = 12` define `usable`. `dataset_v2.csv` contém as 14 features + `target_3m/target_6m/target_12m` **apenas nas linhas `usable`**. `dataset_full.csv` mantém todos os meses com features, `crisis_class`, `in_crisis`, `onset` e os três targets.

| Início | Fim | Meses | Classe |
|---|---|---|---|
| 1990-07 | 1991-03 | 9 | 1 |
| 1997-07 | 1998-12 | 18 | 2 |
| 2000-03 | 2002-10 | 32 | 2 |
| 2007-08 | 2009-06 | 23 | 2 |
| 2010-04 | 2012-08 | 29 | 2 |
| 2020-02 | 2020-04 | 3 | 1 |
| 2022-03 | 2023-05 | 15 | 3 |

Total: 129 meses em crise no período do dataset (1990-02 a 2026-09).

---

## Merge Final

O merge horizontal acontece no `run()` de `app/etl.py`:

1. Cada CSV da camada trusted é lido e indexado por `date`
2. Concatenação horizontal (`pd.concat(..., axis=1)`) — equivalente a um **inner join implícito por data**
3. `dropna()` final garante que apenas os meses com **todas as variáveis disponíveis** entram no dataset
4. O recorte efetivo começa em **fevereiro de 1990** (o VIX começa em janeiro/1990 e o `pct_change` descarta o primeiro mês) e termina no último mês em que as séries mensais, após o `shift(1)`, já estão disponíveis

---

## Execução

```bash
cd ~/tcc/etl
source env/bin/activate
pip install -r requirements.txt

# Uma vez: histórico completo, particionado por mês, até o corte - 1
python -m app.etl --backfill --no-upload

# Rotina (a mesma que a Lambda roda): grava só o mês do corte
python -m app.etl --no-upload

# Valida a regra do alvo e o hash do dataset consolidado
python -m app.targets --check

# Testes
pytest -q
```

**O corte não é o mês corrente.** É o menor último mês de referência entre as
seis séries, lido de `citation_date` (publicação) e `coed` (fim do período) na
página de cada série no FRED — o CSV não traz data de publicação. Se uma série
estiver atrasada, o corte recua para ela e não sobram meses nulos no fim.
Rotina com o corte já gravado é no-op.

Camadas locais em `build/data/` (mesmo layout no S3):

```
raw/<AAAA-MM>/<serie>.csv            # como veio do FRED
trusted/<AAAA-MM>/<serie>.csv        # tratada (reamostragem, diff, shift)
processed/<AAAA-MM>/dataset_full.csv # o mês, features + colunas do alvo
processed/<AAAA-MM>/dataset_v2.csv   # o mês, só linhas usable (pode vir vazio)
processed/<AAAA-MM>/manifest.json    # corte, release por série, contagens, sha256
processed/dataset_v2.csv             # consolidado (entrada do treino)
processed/dataset_full.csv           # consolidado (serving)
processed/latest.json                # versão, período, contagens, episódios e sha256
```

As 12 partições mais novas têm alvo não observável (`usable` vazio; o alvo exige
12 meses de futuro). É esperado: o mês do corte nunca é treinável.

Com `--upload`, os mesmos arquivos vão para `s3://$DATA_BUCKET/<mesma chave>`. A
Lambda (`lambda_function.py`) chama a mesma `run(upload=True)`; o `OUT_DIR` dela
é `/tmp/etl` (o pacote é somente leitura). O backfill é local — são milhares de
objetos e não cabe no tempo de uma Lambda.
