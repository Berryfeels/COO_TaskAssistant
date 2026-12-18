# COO Assistant — User README (set up on your phone)

The COO Assistant is a chat bot that turns what you say into tasks (cards) on
your team Trello board. You talk to it in **SimpleX Chat** — by text or voice
message — in any language; the card on Trello is always written in English.

## 1. Install SimpleX Chat

- iOS: "SimpleX Chat" on the App Store.
- Android: "SimpleX Chat" on Google Play or F-Droid.

Create a profile (a display name, e.g. your first name — the bot uses it to
assign you as responsible on your cards).

## 2. Connect to the bot

Open the bot's **invitation link** (or scan its QR code) in SimpleX — you get
it from whoever runs the bot. Accept the connection request. The bot greets
you and maps your SimpleX contact to your Trello member automatically the
first time you write.

## 3. Talk to it

Just write a normal message, e.g.:

> "Stefano deve comprare il latte entro martedì"
> "Remind Marco to send the invoice on Friday 17:00"
> "Add a card: buy cake for Tuesday"

or send a **voice message** — it is transcribed automatically and treated
like text.

The bot creates/updates the card on Trello **right away** and replies with a
short confirmation (card title, list, due date, responsible member).

Tips:

- Dates can be relative ("tomorrow", "next Tuesday 17:00") — resolved in
  Europe/Berlin time.
- Ask about your board: "what are my open tasks?" — read-only, answered
  immediately.
- If a card looks like a duplicate of an existing one, the bot tells you and
  still creates it — you decide.

## 4. Meeting recordings (kDrive)

Audio files dropped into the team kDrive folder are transcribed once a day
(at 18:00) with speaker diarization, and the tasks mentioned in the meeting
are set on the board automatically. Processed files are renamed with a
`TRANSCRIBED_` prefix, so you can see at a glance which recordings are done.

## 5. Privacy

Messages go: your phone → the bot server → Mistral (language understanding)
and VoiceAI/GWDG (voice transcription) → Trello. Nothing is sold or shared;
the transcript of kDrive recordings is used only to create the tasks.
