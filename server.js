const {
    default: makeWASocket,
    useMultiFileAuthState,
    DisconnectReason,
    fetchLatestBaileysVersion,
    makeCacheableSignalKeyStore
} = require('@whiskeysockets/baileys');
const { Boom } = require('@hapi/boom');
const pino = require('pino');
const express = require('express');
const qrcode = require('qrcode-terminal');
const fs = require('fs');
const path = require('path');

const logger = pino({ level: 'info' }, pino.destination());
const app = express();
const port = process.env.PORT || 3000;
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';
const BACKEND_TIMEOUT_MS = 20_000;
const MAX_RETRIES = 1;
const RETRY_DELAY_MS = 1000;

app.use(express.json());

let sock;
let isConnected = false;
const userLanguageCache = new Map();

const waitingMessages = {
    "Hindi": "⏳ कृपया प्रतीक्षा करें, मैं जानकारी प्राप्त कर रहा हूँ...",
    "English": "⏳ Please wait, I am fetching the information...",
    "Bengali": "⏳ অনুগ্রহ করে অপেক্ষা করুন, আমি তথ্য সংগ্রহ করছি...",
    "Telugu": "⏳ దయచేసి వేచి ఉండండి, నేను సమాచారాన్ని పొందుతున్నాను...",
    "Marathi": "⏳ कृपया प्रतीक्षा करा, मी माहिती मिळवत आहे...",
    "Tamil": "⏳ தயவுசெய்து காத்திருக்கவும், நான் தகவலைப் பெறுகிறேன்...",
    "Gujarati": "⏳ કૃપા કરીને રાહ જુઓ, હું માહિતી લાવી રહ્યો છું...",
    "Kannada": "⏳ ದಯವಿಟ್ಟು ನಿರೀಕ್ಷಿಸಿ, ನಾನು ಮಾಹಿತಿಯನ್ನು ಪಡೆಯುತ್ತಿದ್ದೇನೆ...",
    "Malayalam": "⏳ దయవాయి కాత్తిరిక్కుగ, నేను ಮಾಹಿತಿಗಳು సంగ్రహിക്കുന്നു...",
    "Punjabi": "⏳ ਕਿਰਪਾ ਕਰਕੇ ਉਡੀਕ ਕਰੋ, ਮੈਂ ਜਾਣਕਾਰੀ ਪ੍ਰਾਪਤ ਕਰ ਰਿਹਾ ਹਾਂ..."
};

async function getWaitingMessage(phone) {
    const cleanPhone = phone.replace('@s.whatsapp.net', '');
    if (userLanguageCache.has(cleanPhone)) {
        return waitingMessages[userLanguageCache.get(cleanPhone)] || waitingMessages["English"];
    }

    // Fetch asynchronously for next time
    fetch(`${BACKEND_URL}/api/users/${cleanPhone}`)
        .then(res => res.json())
        .then(result => {
            const lang = result.data?.language;
            if (lang) userLanguageCache.set(cleanPhone, lang);
        })
        .catch(() => {});

    return waitingMessages["English"];
}


async function isBackendAlive() {
    try {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 5000);
        const res = await fetch(`${BACKEND_URL}/`, { signal: controller.signal });
        clearTimeout(timeout);
        return res.ok;
    } catch {
        return false;
    }
}

async function forwardToBackend(phone, text, attempt = 1) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), BACKEND_TIMEOUT_MS);

    try {
        const response = await fetch(`${BACKEND_URL}/api/messages/process`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ phone, text }),
            signal: controller.signal,
        });
        clearTimeout(timeout);

        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return await response.json();
    } catch (error) {
        clearTimeout(timeout);
        const errorType = error.name === 'AbortError' ? 'TIMEOUT' : 'CONNECTION_ERROR';
        logger.error(`[${errorType}] Backend call failed (attempt ${attempt}/${MAX_RETRIES + 1}): ${error.message}`);

        if (attempt <= MAX_RETRIES) {
            await new Promise(resolve => setTimeout(resolve, RETRY_DELAY_MS * attempt));
            return forwardToBackend(phone, text, attempt + 1);
        }
        throw error;
    }
}

async function connectToWhatsApp() {
    const { state, saveCreds } = await useMultiFileAuthState('auth_info');
    const { version, isLatest } = await fetchLatestBaileysVersion();

    logger.info(`Using WhatsApp v${version.join('.')}`);

    sock = makeWASocket({
        version,
        logger: pino({ level: 'silent' }),
        auth: {
            creds: state.creds,
            keys: makeCacheableSignalKeyStore(state.keys, pino({ level: 'silent' })),
        },
        printQRInTerminal: false,
    });

    sock.ev.on('connection.update', (update) => {
        const { connection, lastDisconnect, qr } = update;

        if (qr) qrcode.generate(qr, { small: true });

        if (connection === 'close') {
            isConnected = false;
            const shouldReconnect = lastDisconnect?.error?.output?.statusCode !== DisconnectReason.loggedOut;
            logger.error(`Connection closed. Reconnecting: ${shouldReconnect}`);
            if (shouldReconnect) setTimeout(connectToWhatsApp, 5000); // Backoff for reconnect
        } else if (connection === 'open') {
            isConnected = true;
            logger.info('WhatsApp connected successfully');
        }
    });

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('messages.upsert', async (m) => {
        if (m.type !== 'notify') return;
        
        for (const msg of m.messages) {
            if (msg.key.fromMe || !msg.message) continue;
            
            const from = msg.key.remoteJid;
            const text = msg.message.conversation || msg.message.extendedTextMessage?.text;

            // Ignore group chats
            if (from.endsWith('@g.us')) continue;

            if (text) {
                logger.info(`Message from ${from}: ${text}`);
                
                if (!await isBackendAlive()) {
                    await sock.sendMessage(from, { text: "🔧 Our server is temporarily unavailable. Please try again in a minute." });
                    continue;
                }

                const waitingMsgText = await getWaitingMessage(from);
                const fakeMsgSent = await sock.sendMessage(from, { text: waitingMsgText });
                
                const deleteFake = async () => {
                    if (fakeMsgSent?.key) {
                        try {
                            await sock.sendMessage(from, { delete: fakeMsgSent.key });
                        } catch (e) {
                            logger.warn(`Failed to delete waiting message: ${e.message}`);
                        }
                    }
                };

                try {
                    const cleanPhone = from.replace('@s.whatsapp.net', '');
                    const result = await forwardToBackend(cleanPhone, text);
                    await deleteFake();
                    
                    if (result?.data?.reply) {
                        await sock.sendMessage(from, { text: result.data.reply });
                    } else {
                        await sock.sendMessage(from, { text: "I couldn't process your message. Please type HELP." });
                    }
                } catch (error) {
                    await deleteFake();
                    await sock.sendMessage(from, { text: "Sorry, I'm having trouble processing your message right now." });
                }
            }
        }
    });
}

app.post('/send', async (req, res) => {
    const { to, message } = req.body;
    if (!isConnected) return res.status(503).json({ error: 'WhatsApp is not connected' });
    if (!to || !message) return res.status(400).json({ error: 'Missing to/message' });

    try {
        const jid = to.includes('@s.whatsapp.net') ? to : `${to}@s.whatsapp.net`;
        await sock.sendMessage(jid, { text: message });
        res.status(200).json({ status: 'success', to: jid, message });
    } catch (error) {
        res.status(500).json({ error: 'Failed to send message' });
    }
});

app.get('/health', (req, res) => res.json({ status: 'ok', whatsapp_connected: isConnected }));

const server = app.listen(port, () => logger.info(`Server running on port ${port}`));

connectToWhatsApp().catch(err => logger.error(`Init Error: ${err}`));

const shutdown = () => {
    server.close(() => {
        if (sock) sock.end();
        process.exit(0);
    });
};

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
