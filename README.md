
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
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
| Ingestão | CSV via API FRED, salvo como parquet na camada raw |
| Tipagem | `date` → datetime; valores → numérico |
| Ordenação | Ordenado por data |
| Preenchimento | Forward fill |
| Feature derivada | `real_interest_diff` = `diff(1)` — variação absoluta mês a mês da taxa |
| Shift temporal | `shift(1)` em todas as colunas de valor |
| Limpeza final | `dropna()` |

---

## Variável-Alvo

### 7. `target_12m`
**Fonte:** Eventos de crise definidos manualmente em `crisis_events.csv`

Os eventos históricos de crise foram classificados em 4 classes:

| Classe | Descrição |
|---|---|
| 0 | Normal |
| 1 | Recessão moderada (ex: US Recession/S&L 1990, COVID 2020) |
| 2 | Crise financeira severa (ex: Crise Asiática 1997, Dotcom 2000, GFC 2007, Dívida Soberana Europeia 2010) |
| 3 | Choque inflacionário / ciclo de aperto monetário (ex: 2022) |

| Etapa | Tratamento |
|---|---|
| Expansão temporal | Índice mensal gerado de `1990-01-01` a `2024-12-01` via `date_range(freq='MS')` |
| Propagação de crise | `crisis_class` propagada por `ffill` dentro dos intervalos de cada episódio; períodos sem evento preenchidos com 0 |
| Geração do target | Para cada mês `t`, o `target_12m` olha os 12 meses seguintes e retorna a **primeira classe de crise** encontrada na janela; se não há crise, retorna 0 |
| Resultado | Variável multiclasse (0–3) com antecipação de horizonte de 12 meses |

---

## Merge Final

O merge horizontal é realizado pela função `merge()` em `app/etl.py`:

1. Cada parquet da camada trusted é lido e indexado por `date`
2. Concatenação horizontal (`pd.concat(..., axis=1)`) — equivalente a um **inner join implícito por data**
3. `dropna()` final garante que apenas os meses com **todas as variáveis disponíveis** entram no dataset processado
4. O recorte efetivo começa em **janeiro de 1990** (limite do VIX, série mais recente), e as linhas com NaN introduzidos pelos shifts e diffs são eliminadas automaticamente
