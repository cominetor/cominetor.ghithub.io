# Generatore di schede prodotto Mascus

Questa applicazione Flask consente di incollare il link a un annuncio di Mascus e creare automaticamente un PDF con i dati principali della scheda prodotto.

## Requisiti

- Python 3.11+
- Dipendenze elencate in `requirements.txt`

## Installazione

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Avvio dell'applicazione

```bash
flask --app app run --reload
```

L'applicazione sarà disponibile su <http://127.0.0.1:5000>.

## Utilizzo

1. Inserisci l'URL completo dell'annuncio Mascus nel campo di testo.
2. Premi **Analizza** per estrarre i dati dalla pagina.
3. Controlla le informazioni estratte e, se tutto è corretto, premi **Scarica PDF** per ottenere la scheda prodotto.

## Limitazioni

- L'applicazione effettua lo scraping della pagina di destinazione. Se la struttura HTML di Mascus cambia, potrebbe essere necessario aggiornare il parser.
- Alcuni annunci potrebbero richiedere l'accettazione dei cookie o bloccare lo scraping automatico; in questi casi la generazione della scheda potrebbe fallire.
