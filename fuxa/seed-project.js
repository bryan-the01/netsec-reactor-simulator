/**
 * Seed FUXA's SQLite project store (_appdata/project.fuxap.db) from
 * /fuxa_seed/reactor.fuxap.json on first container startup (or when
 * FUXA_FORCE_SEED=true), applying optional FUXA_PLC_ADDRESS and
 * FUXA_HOLDING_REGISTER_BASE overrides before starting the FUXA server.
 */
'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const SERVER_DIR = '/usr/src/app/FUXA/server';
const APPDATA_DIR = process.env.FUXA_APPDATA_DIR || path.join(SERVER_DIR, '_appdata');
const SEED_FILE = process.env.FUXA_SEED_FILE || '/fuxa_seed/reactor.fuxap.json';
const DB_FILE = path.join(APPDATA_DIR, 'project.fuxap.db');
const HASH_FILE = path.join(APPDATA_DIR, 'project.fuxap.seed.sha256');
const FORCE_SEED = ['1', 'true', 'yes', 'on'].includes(
    String(process.env.FUXA_FORCE_SEED || '').trim().toLowerCase()
);

const prjstorage = require(path.join(SERVER_DIR, 'runtime/project/prjstorage'));

const logger = {
    info: (msg) => console.log(`[fuxa-seed] ${msg}`),
    warn: (msg) => console.warn(`[fuxa-seed] ${msg}`),
    error: (msg) => console.error(`[fuxa-seed] ${msg}`),
};

function applyEnvOverrides(project) {
    const plcAddress = process.env.FUXA_PLC_ADDRESS;
    const registerBaseRaw = process.env.FUXA_HOLDING_REGISTER_BASE;
    const device = project.devices && project.devices.d_openplc_reactor;
    if (!device) {
        return project;
    }

    if (plcAddress && device.property) {
        device.property.address = plcAddress;
    }

    if (registerBaseRaw !== undefined && registerBaseRaw !== '') {
        const newBase = parseInt(registerBaseRaw, 10);
        if (!Number.isNaN(newBase) && device.tags) {
            // Template holding tags are generated with OpenPLC v3 base 1024 (1-based 1025..1034).
            const templateBase = 1024;
            Object.values(device.tags).forEach((tag) => {
                if (tag.memaddress === '400000') {
                    const offset = parseInt(tag.address, 10) - 1 - templateBase;
                    if (offset >= 0) {
                        tag.address = String(newBase + offset + 1);
                    }
                }
            });
        }
    }
    return project;
}

function buildSections(prjcontent) {
    const T = prjstorage.TableType;
    const scs = [];
    Object.keys(prjcontent).forEach((key) => {
        if (key === 'devices') {
            Object.values(prjcontent.devices || {}).forEach((device) => {
                scs.push({ table: T.DEVICES, name: device.id, value: device });
            });
        } else if (key === 'hmi') {
            const hmi = prjcontent.hmi || {};
            Object.keys(hmi).forEach((hk) => {
                if (hk === 'views') {
                    (hmi.views || []).forEach((view) => {
                        scs.push({ table: T.VIEWS, name: view.id, value: view });
                    });
                } else {
                    scs.push({ table: T.GENERAL, name: hk, value: hmi[hk] });
                }
            });
        } else if (key === 'server') {
            scs.push({ table: T.DEVICES, name: 'server', value: prjcontent.server });
        } else if (key === 'texts') {
            (prjcontent.texts || []).forEach((item) => {
                scs.push({ table: T.TEXTS, name: item.name, value: item });
            });
        } else if (key === 'alarms') {
            (prjcontent.alarms || []).forEach((item) => {
                scs.push({ table: T.ALARMS, name: item.name, value: item });
            });
        } else if (key === 'notifications') {
            (prjcontent.notifications || []).forEach((item) => {
                scs.push({ table: T.NOTIFICATIONS, name: item.id, value: item });
            });
        } else if (key === 'scripts') {
            (prjcontent.scripts || []).forEach((item) => {
                scs.push({ table: T.SCRIPTS, name: item.id, value: item });
            });
        } else if (key === 'reports') {
            (prjcontent.reports || []).forEach((item) => {
                scs.push({ table: T.REPORTS, name: item.id, value: item });
            });
        } else if (key === 'recipes' && T.RECIPES) {
            (prjcontent.recipes || []).forEach((item) => {
                scs.push({ table: T.RECIPES, name: item.id, value: item });
            });
        } else {
            scs.push({ table: T.GENERAL, name: key, value: prjcontent[key] });
        }
    });
    return scs;
}

async function main() {
    fs.mkdirSync(APPDATA_DIR, { recursive: true });

    if (!fs.existsSync(SEED_FILE)) {
        logger.warn(`Seed file ${SEED_FILE} not found; starting FUXA with default empty project.`);
        return;
    }

    const raw = fs.readFileSync(SEED_FILE, 'utf8');
    const seedHash = crypto.createHash('sha256').update(raw, 'utf8').digest('hex');
    const previousHash = fs.existsSync(HASH_FILE)
        ? fs.readFileSync(HASH_FILE, 'utf8').trim()
        : '';

    if (fs.existsSync(DB_FILE) && !FORCE_SEED && previousHash === seedHash) {
        logger.info(`Existing project database found at ${DB_FILE}; preserving saved FUXA state.`);
        return;
    }

    const project = applyEnvOverrides(JSON.parse(raw));

    await prjstorage.init({ workDir: APPDATA_DIR }, logger);
    await prjstorage.clearAll();
    const sections = buildSections(project);
    await prjstorage.setSections(sections);
    prjstorage.close();
    fs.writeFileSync(HASH_FILE, `${seedHash}\n`, 'utf8');
    logger.info(`Seeded FUXA project (${sections.length} records) into ${DB_FILE}.`);
}

main().catch((err) => {
    console.error('[fuxa-seed] Failed to seed FUXA project:', err);
    process.exit(1);
});
