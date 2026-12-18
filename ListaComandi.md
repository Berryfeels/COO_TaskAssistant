# ListaComandi — avviare e gestire il sistema COO Assistant

Tutto gira in locale sul Mac: **SimpleX CLI** (agent launchd, sempre attivo)
+ **bot** (container Docker, `restart: unless-stopped`). Dopo un riavvio del
Mac non serve fare nulla: Docker Desktop parte da solo (se hai attivato
"Start Docker Desktop when you log in"), la CLI riparte via launchd, il bot
via Docker.

Percorso del progetto:

```bash
cd /Users/stefanodipuma/LAVORO/EAB/COO_Assistant
```

## Avviare il sistema (se mai spento)

```bash
# 1. SimpleX CLI sulla porta 5225 (parte da sola a ogni login; manuale:)
launchctl load ~/Library/LaunchAgents/com.coo-assistant.simplex.plist

# 2. Bot in Docker
cd /Users/stefanodipuma/LAVORO/EAB/COO_Assistant
docker compose up -d --build
```

## Verificare che sia tutto su

```bash
launchctl list | grep coo-assistant        # deve mostrare un PID
docker compose ps                          # coo_assistant-bot-1 = Up
docker compose logs --tail 5 bot           # deve dire "SimpleX: connected"
```

## Fermare il sistema

```bash
docker compose down                                            # ferma il bot
launchctl unload ~/Library/LaunchAgents/com.coo-assistant.simplex.plist   # ferma la CLI
```

## Comandi utili

```bash
docker compose logs -f bot                 # log in tempo reale del bot
docker compose restart bot                 # riavvia solo il bot
docker compose pull bot && docker compose up -d bot   # aggiorna l'immagine e riavvia
launchctl kickstart -k gui/$(id -u) 2>/dev/null; true # no-op di sicurezza
tail -f ~/Library/Logs/coo-simplex.log     # log della CLI SimpleX
```

## Note per la demo

- Tieni il Mac sveglio: `caffeinate -d` oppure disabilita il sleep
  (Impostazioni di Sistema → Batteria/Energia → impedisci sleep).
- Lo stato persistente: profilo SimpleX in `~/.simplex/coo-bot.db`,
  DB del bot nel volume Docker `coo-data` — sopravvive ai riavvii.
- Il team scrive al bot sull'indirizzo SimpleX del suo profilo (visibile nei
  log della CLI al primo avvio).
- **Vocali**: la CLI salva i file vocali sul Mac in `~/Downloads`; il
  container del bot vede la home del Mac in sola lettura (mount in
  `docker-compose.yml`), quindi la trascrizione VoiceAI funziona. Se mai
  desse `Errno 2` sul percorso `/Users/...`, è il mount mancante: ricrea il
  container con `docker compose up -d bot`.
- **Pulizia vocali**: il file vocale SimpleX viene cancellato **sempre**
  dopo la trascrizione, anche se fallisce (`VOICEAI_DELETE_AFTER=true`,
  default — vedi DevOp_README §2). Non riguarda le registrazioni kDrive, che
  restano in kDrive (gestite dal suffisso `TRANSCRIBED_`). Così non si
  accumula audio né sul Mac né sui server.
