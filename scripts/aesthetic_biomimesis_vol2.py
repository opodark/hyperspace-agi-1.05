#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Aesthetic Biomimesis Volume 2 — Autonomous Multi-Genre & Cross-Genre Mashup Lab.

Features:
- OMEN Gemma 4 26B (:8889) primary lyricist (with Mac Ollama gemma4:12b fallback)
- Zero-repeat persistent poetry deduplication (scans existing .md files + 25-author cooldown)
- Dual poetry sources: 36 World Public-Domain Poets + PoetryDB live (filtered against repeats)
- Full shuffle-bag across 34 distinct genres & wild cross-genre mashups (Jazz, Rock, Metal,
  Electronic, Ethnic/World, Soul/Funk, Reggae, Latin/Tango, Classical, Hip-Hop, Mashups)
- Studio hi-fi mastering captions (no lo-fi/vinyl crackle artifacts)
- ASUS ACE Music V1 Flash (:23766, streaming auto-duration MP3)
"""
from __future__ import annotations

import collections
import json
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Deque, Dict, List, Set

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data" / "research" / "epics" / "super_epic_aesthetic_biomimesis_v4"))

from aesthetic_memory import AestheticMemory
from integrations.ace_step import AceMusicClient, MusicRequest
from multimodal_director import ArtworkBrief, MultimodalDirector

OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "vol2_aesthetic_biomimesis"
LOG_FILE = ROOT / "data" / "reports" / "aesthetic_biomimesis_vol2.log"
OMEN_GEMMA_BASE = "http://100.104.238.125:8889"
MAC_OLLAMA = "http://127.0.0.1:11434/api/chat"
ASUS_ACE_URL = "http://100.64.31.18:23766"


# ---------------------------------------------------------------------------
# 34-style Shuffle Bag: Pure Genres + Wild Cross-Genre Mashups (No 70/30 cap!)
# ---------------------------------------------------------------------------
GENRE_LAB_STYLES: List[Dict[str, Any]] = [
    # --- JAZZ ---
    {"tag": "jazz_cool_quartet", "family": "jazz", "bpm": 108, "vocal_hint": "smooth velvet crooning jazz vocal",
     "subgenre": "Studio mastered hi-fi nocturnal cool jazz quartet, warm upright double bass walking line, brushed snare drums, smoky tenor saxophone, grand piano chords, crystal clear expressive jazz vocal, pristine stereo mix, smooth fade-out"},
    {"tag": "jazz_nu_acid", "family": "jazz", "bpm": 116, "vocal_hint": "soulful modern jazz-funk vocal",
     "subgenre": "Studio mastered hi-fi modern acid jazz and nu-jazz fusion, groovy Fender Rhodes, tight syncopated live drums, punchy muted trumpet, deep warm bass guitar, crystal clear expressive vocal, clean polished mastering"},
    {"tag": "jazz_gypsy_manouche", "family": "jazz", "bpm": 146, "vocal_hint": "charismatic theatrical swing vocal",
     "subgenre": "Studio mastered hi-fi Parisian gypsy jazz manouche, virtuosic acoustic Selmer guitars, soaring jazz violin, swinging upright bass, crisp lively rhythm, crystal clear expressive vocal, warm acoustic room"},

    # --- ROCK & METAL ---
    {"tag": "rock_post_cinematic", "family": "rock", "bpm": 124, "vocal_hint": "soaring emotional indie-rock vocal",
     "subgenre": "Studio mastered hi-fi cinematic post-rock anthem, shimmering delay electric guitars, dynamic live drums building to epic crescendo, warm bass, orchestral cello swells, crystal clear emotional vocal, clean fade-out"},
    {"tag": "rock_psychedelic_70s", "family": "rock", "bpm": 118, "vocal_hint": "expressive classic rock vocal",
     "subgenre": "Studio mastered hi-fi 1970s psychedelic progressive rock, soaring fuzz-free warm overdrive electric guitar, Hammond B3 organ, dynamic live rock drums, melodic bassline, crystal clear charismatic vocal"},
    {"tag": "rock_shoegaze_dream", "family": "rock", "bpm": 130, "vocal_hint": "ethereal dreamy melodic vocal",
     "subgenre": "Studio mastered hi-fi lush dream-pop shoegaze rock, wide shimmering chorus guitars, tight crisp punchy drums, warm melodic bass, crystal clear ethereal floating vocal, polished wide stereo"},
    {"tag": "rock_desert_blues", "family": "rock", "bpm": 96, "vocal_hint": "gritty soulful blues-rock vocal",
     "subgenre": "Studio mastered hi-fi desert blues-rock, resonant slide electric guitar riffs, deep heavy tom groove, warm tube bass, soulful harmonica accents, crystal clear passionate vocal, smooth ending"},

    # --- ELECTRONIC ---
    {"tag": "elec_liquid_dnb", "family": "electronic", "bpm": 172, "vocal_hint": "smooth uplifting melodic vocal",
     "subgenre": "Studio mastered hi-fi liquid drum and bass, crisp rolling breakbeats, deep warm Reese sub-bass, shimmering atmospheric pads, clean grand piano melody, crystal clear luminous vocal, smooth fade-out"},
    {"tag": "elec_melodic_techno", "family": "electronic", "bpm": 132, "vocal_hint": "hypnotic poetic vocal",
     "subgenre": "Studio mastered hi-fi Berlin melodic techno, tight clean four-on-the-floor kick, sparkling analog synth arpeggios, evolving emotional pads, crisp hi-hats, crystal clear hypnotic vocal, clean ending"},
    {"tag": "elec_melodic_dubstep", "family": "electronic", "bpm": 140, "vocal_hint": "ethereal soaring emotional vocal",
     "subgenre": "Studio mastered hi-fi atmospheric melodic dubstep, clean deep resonant sub-bass drops, crystalline piano notes, sharp half-time snare, lush strings, crystal clear ethereal vocal, smooth fade-out"},
    {"tag": "elec_synthwave_80s", "family": "electronic", "bpm": 114, "vocal_hint": "nostalgic 80s neon pop-rock vocal",
     "subgenre": "Studio mastered hi-fi 1980s retro-futuristic synthwave, warm analog Juno pads, pulsing arpeggiated bass, crisp gated reverb snare, soaring electric guitar solo, crystal clear passionate vocal"},
    {"tag": "elec_french_electrofunk", "family": "electronic", "bpm": 122, "vocal_hint": "groovy catchy electro-funk vocal",
     "subgenre": "Studio mastered hi-fi French touch electro-funk house, funky slap bass guitar, crisp four-on-the-floor groove, sparkling vocoder-free clean synths, bright brass stabs, crystal clear groovy vocal"},
    {"tag": "elec_ambient_idm", "family": "electronic", "bpm": 106, "vocal_hint": "intimate poetic spoken-sung vocal",
     "subgenre": "Studio mastered hi-fi ethereal ambient IDM electronic, crystalline modular synth arpeggios, intricate crisp micro-percussion, deep warm sub bass, crystal clear intimate poetic vocal, gentle fade-out"},

    # --- ETHNIC & WORLD ---
    {"tag": "ethnic_flamenco", "family": "ethnic", "bpm": 126, "vocal_hint": "passionate Andalusian cante vocal",
     "subgenre": "Studio mastered hi-fi modern Andalusian flamenco, virtuosic nylon-string acoustic guitar rasgueado, crisp palmas handclaps, deep wooden cajon percussion, passionate violin, crystal clear emotional vocal"},
    {"tag": "ethnic_persian_oud", "family": "ethnic", "bpm": 98, "vocal_hint": "mystical resonant melodic vocal",
     "subgenre": "Studio mastered hi-fi contemporary Persian and Middle Eastern ensemble, resonant oud and santoor melodies, haunting ney flute, intricate frame drum percussion, warm cello drone, crystal clear expressive vocal"},
    {"tag": "ethnic_japanese_koto", "family": "ethnic", "bpm": 94, "vocal_hint": "serene expressive poetic vocal",
     "subgenre": "Studio mastered hi-fi cinematic Japanese world fusion, delicate koto harp plucks, expressive shakuhachi bamboo flute, deep resonant taiko drums, lush chamber strings, crystal clear serene vocal"},
    {"tag": "ethnic_afrobeat", "family": "ethnic", "bpm": 118, "vocal_hint": "energetic rhythmic Afrobeat vocal",
     "subgenre": "Studio mastered hi-fi West African Afrobeat celebration, interlocking clean electric guitars, vibrant brass horn section, rich polyrhythmic congas and talking drums, deep funky bass, crystal clear joyful vocal"},
    {"tag": "ethnic_celtic_folk", "family": "ethnic", "bpm": 128, "vocal_hint": "lyrical storytelling folk vocal",
     "subgenre": "Studio mastered hi-fi modern Celtic acoustic folk, lively solo fiddle, airy Irish tin whistle, driving bodhran frame drum, warm acoustic guitar and harp, crystal clear lyrical storytelling vocal"},
    {"tag": "ethnic_indian_sitar", "family": "ethnic", "bpm": 104, "vocal_hint": "soulful meditative melodic vocal",
     "subgenre": "Studio mastered hi-fi Indian classical fusion, sparkling sitar ragas, crisp virtuosic tabla rhythms, warm tanpura drone, modern acoustic bass, crystal clear soulful vocal, pristine studio clarity"},
    {"tag": "ethnic_balkan_brass", "family": "ethnic", "bpm": 144, "vocal_hint": "fiery celebratory folk vocal",
     "subgenre": "Studio mastered hi-fi energetic Balkan gypsy brass band, blazing trumpets, deep bouncy tuba bassline, fast accordion runs, driving snare drum, crystal clear theatrical charismatic vocal"},

    # --- SOUL, REGGAE, LATIN, CLASSICAL, HIP-HOP ---
    {"tag": "soul_gospel_neo", "family": "soul", "bpm": 86, "vocal_hint": "deep soulful gospel-R&B vocal",
     "subgenre": "Studio mastered hi-fi lush neo-soul and gospel, warm Hammond organ, rich backing choir harmonies, velvety bass guitar, crisp laid-back live pocket drums, crystal clear powerhouse soulful vocal"},
    {"tag": "reggae_roots_dub", "family": "reggae", "bpm": 78, "vocal_hint": "warm conscious reggae vocal",
     "subgenre": "Studio mastered hi-fi modern roots dub reggae, deep round sub-bass groove, crisp off-beat guitar skank, warm organ bubbles, spacious clean dub delays, crystal clear charismatic vocal"},
    {"tag": "latin_bossa_nova", "family": "latin", "bpm": 112, "vocal_hint": "intimate silky bossa nova vocal",
     "subgenre": "Studio mastered hi-fi Rio de Janeiro bossa nova, warm nylon acoustic guitar syncopation, soft brushed rimshot drums, velvety upright bass, lyrical flute solo, crystal clear intimate silky vocal"},
    {"tag": "latin_tango_nuevo", "family": "latin", "bpm": 120, "vocal_hint": "dramatic passionate tango vocal",
     "subgenre": "Studio mastered hi-fi Buenos Aires tango nuevo, expressive bandoneon accordion, dramatic staccato violin and cello, percussive grand piano, upright bass, crystal clear passionate theatrical vocal"},
    {"tag": "classical_baroque_chamber", "family": "classical", "bpm": 100, "vocal_hint": "pure lyrical classical vocal",
     "subgenre": "Studio mastered hi-fi neoclassical baroque chamber music, sparkling harpsichord arpeggios, rich string quartet, soaring solo cello, crisp concert hall acoustics, crystal clear lyrical vocal"},
    {"tag": "hiphop_cinematic_boombap", "family": "hiphop", "bpm": 92, "vocal_hint": "sharp expressive rhythmic rap vocal",
     "subgenre": "Studio mastered hi-fi cinematic orchestral boom-bap hip hop, grand piano chords, tight punchy snare, deep clean sub bass, dramatic strings, crystal clear expressive rap vocal, smooth fade-out"},

    # --- WILD CROSS-GENRE MASHUPS (Experimental ACE Stress-Tests!) ---
    {"tag": "mashup_baroque_dubstep", "family": "mashup", "bpm": 140, "vocal_hint": "dramatic theatrical melodic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: 18th-century Baroque harpsichord and classical string quartet colliding with heavy melodic dubstep sub-bass drops and sharp half-time drums, crystal clear dramatic vocal"},
    {"tag": "mashup_flamenco_dnb", "family": "mashup", "bpm": 172, "vocal_hint": "passionate fast-flowing flamenco-electronic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: virtuosic Spanish flamenco nylon guitar and palmas fused with fast 172 BPM liquid drum and bass breakbeats and deep warm sub-bass, crystal clear passionate vocal"},
    {"tag": "mashup_koto_jazz_idm", "family": "mashup", "bpm": 116, "vocal_hint": "intimate expressive poetic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: traditional Japanese koto and shakuhachi flute fused with smoky cool jazz saxophone, warm upright bass and crisp futuristic IDM electronic micro-beats, crystal clear expressive vocal"},
    {"tag": "mashup_balkan_techno", "family": "mashup", "bpm": 134, "vocal_hint": "wild energetic rhythmic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: fiery Balkan brass trumpets and bouncy accordion colliding with pounding Berlin melodic techno four-on-the-floor kick and analog synth arpeggios, crystal clear vocal"},
    {"tag": "mashup_tango_triphop", "family": "mashup", "bpm": 88, "vocal_hint": "smoky noir intimate vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: dramatic Argentine bandoneon tango nuevo fused with dark cinematic trip-hop sub-bass, crisp slow breakbeat drums and nocturnal piano, crystal clear smoky vocal"},
    {"tag": "mashup_celtic_synthwave", "family": "mashup", "bpm": 122, "vocal_hint": "soaring anthemic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: lively Celtic fiddle and Irish harp fused with 1980s retro synthwave analog bass, shimmering arpeggios and crisp gated snare, crystal clear soaring vocal"},
    {"tag": "mashup_sitar_afrobeat_funk", "family": "mashup", "bpm": 116, "vocal_hint": "groovy joyful rhythmic vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: sparkling Indian sitar and tabla fused with West African Afrobeat horn section, slap bass funk and crisp polyrhythmic drums, crystal clear vibrant vocal"},
    {"tag": "mashup_opera_hiphop", "family": "mashup", "bpm": 94, "vocal_hint": "bold cinematic rap meets operatic chorus vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: dramatic Italian grand opera strings and soaring choral swells colliding with hard punchy golden-era boom-bap hip hop drums and deep bass, crystal clear expressive vocal"},
    {"tag": "mashup_bossa_idm", "family": "mashup", "bpm": 110, "vocal_hint": "delicate warm intimate vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: warm Brazilian bossa nova nylon guitar and soft flute fused with futuristic crystalline IDM electronic micro-beats and warm sub-bass, crystal clear silky vocal"},

    # --- EXTRA GLOBAL, RETRO, URBAN & ACOUSTIC GENRES (40+ more distinct styles!) ---
    {"tag": "world_fado_portuguese", "family": "ethnic", "bpm": 84, "vocal_hint": "deep saudade melancholic vocal",
     "subgenre": "Studio mastered hi-fi Portuguese Lisbon Fado, shimmering 12-string guitarra portuguesa, warm classical acoustic guitar, subtle upright bass, crystal clear emotional saudade vocal"},
    {"tag": "world_gnawa_moroccan", "family": "ethnic", "bpm": 106, "vocal_hint": "hypnotic desert chant vocal",
     "subgenre": "Studio mastered hi-fi Moroccan Gnawa trance fusion, deep resonant guembri bass lute, crisp metallic qraqeb castanets, hypnotic polyrhythmic hand drums, crystal clear soulful vocal"},
    {"tag": "world_tuareg_desert_blues", "family": "ethnic", "bpm": 112, "vocal_hint": "warm Saharan desert-blues vocal",
     "subgenre": "Studio mastered hi-fi Saharan Tuareg desert blues, hypnotic clean Pentatonic electric guitar riffs, driving calabash percussion, warm bassline, crystal clear expressive vocal"},
    {"tag": "world_qawwali_sufi", "family": "ethnic", "bpm": 118, "vocal_hint": "ecstatic Sufi devotional vocal",
     "subgenre": "Studio mastered hi-fi modern Sufi Qawwali ensemble, soaring harmonium melodies, crisp dholak and tabla percussion, rhythmic handclaps, crystal clear ecstatic vocal"},
    {"tag": "world_gamelan_ambient", "family": "ethnic", "bpm": 92, "vocal_hint": "serene meditative vocal",
     "subgenre": "Studio mastered hi-fi Balinese Gamelan ambient fusion, shimmering bronze metallophones, deep resonant gongs, warm modern sub-bass, crystal clear serene vocal"},
    {"tag": "world_klezmer_clarinet", "family": "ethnic", "bpm": 132, "vocal_hint": "expressive theatrical folk vocal",
     "subgenre": "Studio mastered hi-fi celebratory Klezmer ensemble, expressive weeping and laughing clarinet, lively accordion, upright bass, crisp snare, crystal clear theatrical vocal"},
    {"tag": "world_cumbia_psychedelic", "family": "latin", "bpm": 98, "vocal_hint": "groovy tropical cumbia vocal",
     "subgenre": "Studio mastered hi-fi Peruvian psychedelic chicha cumbia, twangy clean surf-reverb electric guitar, guiro scraper, deep bouncy bass, timbales, crystal clear groovy vocal"},
    {"tag": "world_salsa_dura", "family": "latin", "bpm": 180, "vocal_hint": "energetic passionate salsa vocal",
     "subgenre": "Studio mastered hi-fi classic 1970s New York salsa dura, fiery brass trumpets and trombones, montuno grand piano, crisp congas, bongos, cowbell, crystal clear passionate vocal"},
    {"tag": "world_samba_pagode", "family": "latin", "bpm": 102, "vocal_hint": "warm joyful Brazilian vocal",
     "subgenre": "Studio mastered hi-fi Rio de Janeiro samba, bright cavaquinho ukulele, surdo bass drum, pandeiro tambourine, warm acoustic guitar, crystal clear joyful vocal"},
    {"tag": "world_mariachi_bolero", "family": "latin", "bpm": 86, "vocal_hint": "romantic dramatic bolero vocal",
     "subgenre": "Studio mastered hi-fi romantic Mexican bolero, warm acoustic requinto guitar, lush mariachi violins, deep guitarron bass, soft maracas, crystal clear passionate vocal"},
    {"tag": "retro_city_pop_80s", "family": "pop", "bpm": 116, "vocal_hint": "glossy 80s Tokyo city-pop vocal",
     "subgenre": "Studio mastered hi-fi 1980s Japanese Tokyo City Pop, sparkling Fender Rhodes, slap bassline, lush brass stabs, crisp gated snare, clean funk rhythm guitar, crystal clear glossy vocal"},
    {"tag": "retro_italo_disco", "family": "electronic", "bpm": 124, "vocal_hint": "catchy melodic 80s Euro-disco vocal",
     "subgenre": "Studio mastered hi-fi 1980s Italo-Disco, pulsing octave analog synth bassline, bright arpeggiated leads, crisp LinnDrum claps, lush string synths, crystal clear melodic vocal"},
    {"tag": "retro_motown_soul", "family": "soul", "bpm": 108, "vocal_hint": "classic 60s Motown soul vocal",
     "subgenre": "Studio mastered hi-fi 1960s Detroit Motown soul, tambourine-driven pocket drums, melodic walking bass, bright baritone sax, warm Rhodes, crystal clear powerhouse soul vocal"},
    {"tag": "retro_funk_70s_p_funk", "family": "soul", "bpm": 110, "vocal_hint": "charismatic groovy funk vocal",
     "subgenre": "Studio mastered hi-fi 1970s horn-driven funk, tight syncopated slap bass, wah-wah rhythm guitar, Clavinet keys, punchy live drums, crystal clear charismatic vocal"},
    {"tag": "retro_doo_wop_50s", "family": "pop", "bpm": 76, "vocal_hint": "sweet 1950s crooner vocal",
     "subgenre": "Studio mastered hi-fi 1950s doo-wop ballad, warm upright bass, triplet grand piano arpeggios, brushed snare, lush backing vocal harmonies, crystal clear romantic crooner vocal"},
    {"tag": "urban_uk_garage_2step", "family": "electronic", "bpm": 132, "vocal_hint": "smooth soulful UKG vocal",
     "subgenre": "Studio mastered hi-fi London UK Garage 2-step, shuffled crisp hi-hats, warm skipping sub-bass, soulful chopped Rhodes chords, crystal clear smooth vocal"},
    {"tag": "urban_french_chanson", "family": "pop", "bpm": 90, "vocal_hint": "intimate poetic French chanson vocal",
     "subgenre": "Studio mastered hi-fi modern French chanson, expressive upright piano, warm accordion, brushed acoustic drums, chamber cello, crystal clear intimate storytelling vocal"},
    {"tag": "urban_chillhop_lounge", "family": "hiphop", "bpm": 82, "vocal_hint": "relaxed smooth spoken-rap vocal",
     "subgenre": "Studio mastered hi-fi clean studio chillhop lounge, warm jazz guitar chords, crisp soft boom-bap drums, deep round bass, crystal clear relaxed vocal"},
    {"tag": "urban_trap_orchestral", "family": "hiphop", "bpm": 136, "vocal_hint": "confident modern melodic rap vocal",
     "subgenre": "Studio mastered hi-fi cinematic orchestral trap, crisp rolling hi-hats, deep clean 808 sub-bass, dramatic grand piano and violins, crystal clear melodic rap vocal"},
    {"tag": "elec_psytrance_melodic", "family": "electronic", "bpm": 138, "vocal_hint": "hypnotic cosmic ethereal vocal",
     "subgenre": "Studio mastered hi-fi melodic progressive psytrance, rolling 16th-note bassline, sparkling acid arpeggios, wide atmospheric pads, crystal clear cosmic vocal"},
    {"tag": "elec_deep_house_organic", "family": "electronic", "bpm": 120, "vocal_hint": "warm soulful house vocal",
     "subgenre": "Studio mastered hi-fi organic deep house, warm marimba and acoustic percussion, deep rounded sub-bass, lush Rhodes pads, four-on-the-floor kick, crystal clear soulful vocal"},
    {"tag": "elec_vaporwave_chill", "family": "electronic", "bpm": 88, "vocal_hint": "dreamy nostalgic vocal",
     "subgenre": "Studio mastered hi-fi clean dreamy vaporwave chillout, lush 80s DX7 electric piano, smooth sax melody, slow crisp drums, warm stereo chorus, crystal clear dreamy vocal"},
    {"tag": "elec_breakbeat_nu_skool", "family": "electronic", "bpm": 130, "vocal_hint": "energetic punchy vocal",
     "subgenre": "Studio mastered hi-fi nu-skool breakbeat, punchy syncopated drum breaks, clean acid bassline, bright synth stabs, crystal clear energetic vocal"},
    {"tag": "folk_bluegrass_americana", "family": "folk", "bpm": 134, "vocal_hint": "warm storytelling Americana vocal",
     "subgenre": "Studio mastered hi-fi modern acoustic bluegrass Americana, sparkling banjo rolls, lively mandolin, upright bass, warm acoustic guitar, crystal clear storytelling vocal"},
    {"tag": "folk_nordic_ambient", "family": "folk", "bpm": 86, "vocal_hint": "ethereal Nordic folk vocal",
     "subgenre": "Studio mastered hi-fi Nordic Scandinavian ambient folk, resonant nyckelharpa bowed strings, airy wooden flute, deep frame drum, lush reverb, crystal clear ethereal vocal"},
    {"tag": "rock_surf_60s", "family": "rock", "bpm": 148, "vocal_hint": "bright energetic 60s rock vocal",
     "subgenre": "Studio mastered hi-fi 1960s California surf rock, twangy spring-reverb clean electric guitar, driving live drums, melodic bass, bright Farfisa organ, crystal clear energetic vocal"},
    {"tag": "rock_math_indie", "family": "rock", "bpm": 128, "vocal_hint": "bright expressive indie vocal",
     "subgenre": "Studio mastered hi-fi clean math-rock indie, interlocking tapping clean electric guitars, crisp dynamic drums, melodic bass, crystal clear expressive vocal"},
    {"tag": "classical_minimalist_piano", "family": "classical", "bpm": 96, "vocal_hint": "pure intimate chamber vocal",
     "subgenre": "Studio mastered hi-fi contemporary minimalist neoclassical, repeating felt-free grand piano arpeggios, warm solo cello, subtle string ensemble, crystal clear intimate vocal"},
    {"tag": "classical_gregorian_ambient", "family": "classical", "bpm": 74, "vocal_hint": "deep resonant choral vocal",
     "subgenre": "Studio mastered hi-fi modern sacred ambient choir, cathedral pipe organ, lush vocal harmonies, deep warm cello drone, crystal clear resonant vocal"},
    {"tag": "jazz_bebop_fast", "family": "jazz", "bpm": 176, "vocal_hint": "agile scat-inspired jazz vocal",
     "subgenre": "Studio mastered hi-fi energetic 1950s bebop jazz, virtuosic alto sax, fast walking upright bass, crisp ride cymbal, percussive piano comping, crystal clear agile vocal"},
    {"tag": "jazz_electro_swing", "family": "jazz", "bpm": 126, "vocal_hint": "playful vintage-modern swing vocal",
     "subgenre": "Studio mastered hi-fi modern electro-swing, snappy vintage brass horns, lively clarinet, tight modern house kick and bass, crystal clear playful vocal"},
    {"tag": "reggae_ska_rocksteady", "family": "reggae", "bpm": 138, "vocal_hint": "upbeat joyful ska vocal",
     "subgenre": "Studio mastered hi-fi 1960s Jamaican ska and rocksteady, bright horn section, crisp off-beat guitar and piano skank, walking bass, crystal clear joyful vocal"},
    {"tag": "mashup_gnawa_deephouse", "family": "mashup", "bpm": 122, "vocal_hint": "hypnotic soulful vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: Moroccan Gnawa guembri lute and qraqeb fused with warm Berlin deep house four-on-the-floor kick and analog pads, crystal clear vocal"},
    {"tag": "mashup_mariachi_synthpop", "family": "mashup", "bpm": 118, "vocal_hint": "dramatic catchy vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: Mexican mariachi trumpets and acoustic guitarron fused with 1980s synth-pop arpeggios and gated snare, crystal clear dramatic vocal"},
    {"tag": "mashup_gregorian_dnb", "family": "mashup", "bpm": 170, "vocal_hint": "soaring ethereal choral vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: cathedral pipe organ and sacred choir harmonies colliding with fast 170 BPM liquid drum and bass breakbeats and deep sub-bass, crystal clear vocal"},
    {"tag": "mashup_fado_triphop", "family": "mashup", "bpm": 84, "vocal_hint": "deep saudade noir vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: Portuguese 12-string Fado guitar fused with dark cinematic trip-hop sub-bass and crisp slow breakbeat drums, crystal clear emotional vocal"},
    {"tag": "mashup_bluegrass_electro", "family": "mashup", "bpm": 128, "vocal_hint": "energetic storytelling vocal",
     "subgenre": "Studio mastered hi-fi experimental genre mashup: fast Appalachian banjo and fiddle fused with French touch electro-funk bassline and crisp four-on-the-floor house drums, crystal clear vocal"},
]

# ---------------------------------------------------------------------------
# Focused Electronic Session Pool (GOA, Techno, House, Minimal, Modular Tekno)
# ---------------------------------------------------------------------------
ELECTRONIC_SESSION_STYLES: List[Dict[str, Any]] = [
    {"tag": "elec_goa_trance", "family": "electronic", "bpm": 142, "vocal_hint": "sparse hypnotic cosmic vocal",
     "subgenre": "Studio mastered hi-fi classic 1990s Goa Trance, swirling 303 acid squelches, spiraling Eastern-scale synth arpeggios, driving rolling 16th-note bassline, punchy kick, spacious hypnotic vocal phrases"},
    {"tag": "elec_berlin_techno", "family": "electronic", "bpm": 134, "vocal_hint": "minimalist dark spoken vocal",
     "subgenre": "Studio mastered hi-fi hypnotic Berlin warehouse techno, deep rumbling sub-kick, crisp metallic percussion, evolving dark analog synth stabs, wide cavernous reverb, sparse hypnotic vocal phrases"},
    {"tag": "elec_minimal_techno", "family": "electronic", "bpm": 126, "vocal_hint": "clean intimate minimal vocal",
     "subgenre": "Studio mastered hi-fi stripped-back German minimal techno, surgical micro-clicks, deep rubbery sine bassline, subtle dub chords, tight groove, sparse crisp vocal phrases"},
    {"tag": "elec_modular_tekno", "family": "electronic", "bpm": 138, "vocal_hint": "raw futuristic robotic-poetic vocal",
     "subgenre": "Studio mastered hi-fi Eurorack modular tekno, raw Buchla-style FM bleeps, driving four-on-the-floor kick, resonant filter sweeps, polyrhythmic modular sequencer, sparse futuristic vocal phrases"},
    {"tag": "elec_deep_house", "family": "electronic", "bpm": 122, "vocal_hint": "warm soulful house vocal",
     "subgenre": "Studio mastered hi-fi Chicago & Berlin deep house, warm Rhodes chords, rolling sub-bassline, crisp 909 hi-hats, lush atmospheric pads, sparse soulful vocal phrases"},
    {"tag": "elec_tech_house", "family": "electronic", "bpm": 127, "vocal_hint": "groovy rhythmic house vocal",
     "subgenre": "Studio mastered hi-fi modern underground tech house, punchy club kick, groovy syncopated bassline, crisp shakers and claps, filtered synth stabs, sparse rhythmic vocal hooks"},
    {"tag": "elec_dub_techno", "family": "electronic", "bpm": 118, "vocal_hint": "ethereal echo-drenched vocal",
     "subgenre": "Studio mastered hi-fi Basic Channel style dub techno, warm tape-delayed minor chords, deep sub-bass pulse, crisp vinyl-free clean hiss-free percussion, sparse ethereal vocal phrases"},
    {"tag": "elec_acid_house_303", "family": "electronic", "bpm": 125, "vocal_hint": "hypnotic classic house vocal",
     "subgenre": "Studio mastered hi-fi Roland TB-303 acid house, squelching resonant acid bassline, classic 808/909 drum groove, warm piano stabs, sparse hypnotic vocal phrases"},
]


# ---------------------------------------------------------------------------
# Curated World Poetry Anthology (36 Public-Domain Poets across 15+ traditions)
# ---------------------------------------------------------------------------
WORLD_POETRY_ANTHOLOGY: List[Dict[str, str]] = [
    {"author": "Dante Alighieri", "title": "L'Amor che Move il Sole", "original_text": "Nel mezzo del cammin di nostra vita / mi ritrovai per una selva oscura, / ma poi uscimmo a riveder le stelle, / l'amor che move il sole e l'altre stelle."},
    {"author": "Giacomo Leopardi", "title": "Canto Notturno di un Pastore Errante", "original_text": "Che fai tu, luna, in ciel? dimmi, che fai, / silenziosa luna? / Sorgi la sera, e vai, / contemplando i deserti; indi ti posi."},
    {"author": "Ugo Foscolo", "title": "Alla Sera", "original_text": "Forse perché della fatal quiete / tu sei l'immago, a me sì cara vieni, / o sera! E quando ti corteggian liete / le nubi estive e i zeffiri sereni."},
    {"author": "Giovanni Pascoli", "title": "X Agosto", "original_text": "San Lorenzo, io lo so perché tanto / di stelle per l'aria tranquilla / arde e cade, perché sì gran pianto / nel concavo cielo sfavilla."},
    {"author": "Dino Campana", "title": "La Chimera", "original_text": "Non so se tra rocce il tuo pallido / viso m'apparve, o sorriso / di lontananze ignote / fosti, la china eburnea / fronte fulgente o giovine."},
    {"author": "Francesco Petrarca", "title": "Solo e Pensoso", "original_text": "Solo e pensoso i più deserti campi / vo mesurando a passi tardi e lenti, / e gli occhi porto per fuggire intenti / ove vestigio uman l'arena stampi."},
    {"author": "Guido Gozzano", "title": "La Signorina Felicita", "original_text": "Signorina Felicita, a quest'ora / scende la sera nel giardino antico / della tua casa. Nel mio cuore amico / scende il ricordo."},
    {"author": "Matsuo Basho", "title": "Vento d'Autunno e Stagno Antico", "original_text": "An old silent pond / A frog jumps into the pond— / Splash! Silence again. / Autumn moonlight— / a worm digs silently / into the chestnut."},
    {"author": "Kobayashi Issa", "title": "Mondo di Rugiada", "original_text": "This dewdrop world— / Is a dewdrop world, / And yet, and yet. / O snail, climb Mount Fuji, / But slowly, slowly!"},
    {"author": "Ono no Komachi", "title": "Colori del Fiore", "original_text": "The color of the flowers has already faded away, / while in idle thoughts my life passes vainly by, / as I watch the long rains fall."},
    {"author": "Jalal al-Din Rumi", "title": "La Casa degli Ospiti", "original_text": "This being human is a guest house. / Every morning a new arrival. / A joy, a depression, a meanness, / welcome and entertain them all!"},
    {"author": "Hafiz of Shiraz", "title": "La Luce che Rido", "original_text": "Even after all this time / the sun never says to the earth, / 'You owe me.' / Look what happens with a love like that— / it lights the whole sky."},
    {"author": "Omar Khayyam", "title": "Rubaiyat della Coppa", "original_text": "Awake! for Morning in the Bowl of Night / Has flung the Stone that puts the Stars to Flight: / And Lo! the Hunter of the East has caught / The Sultan's Turret in a Noose of Light."},
    {"author": "Khalil Gibran", "title": "Sulla Gioia e sul Dolore", "original_text": "Your joy is your sorrow unmasked. / And the selfsame well from which your laughter rises / was oftentimes filled with your tears."},
    {"author": "Federico Garcia Lorca", "title": "Romance Sonambulo", "original_text": "Verde que te quiero verde. / Verde viento. Verdes ramas. / El barco sobre la mar / y el caballo en la montaña."},
    {"author": "Antonio Machado", "title": "Caminante No Hay Camino", "original_text": "Caminante, son tus huellas / el camino y nada más; / caminante, no hay camino, / se hace camino al andar."},
    {"author": "Gustavo Adolfo Becquer", "title": "Volveran las Oscuras Golondrinas", "original_text": "Volverán las oscuras golondrinas / en tu balcón sus nidos a colgar, / y otra vez con el ala a sus cristales / jugando llamarán."},
    {"author": "Sor Juana Ines de la Cruz", "title": "Detente Sombra", "original_text": "Detente, sombra de mi bien esquivo, / imagen del hechizo que más quiero, / bella ilusión por quien alegre muero, / dulce ficción por quien penosa vivo."},
    {"author": "Ruben Dario", "title": "Cancion de Otono en Primavera", "original_text": "Juventud, divino tesoro, / ¡ya te vas para no volver! / Cuando quiero llorar, no lloro... / y a veces lloro sin querer."},
    {"author": "Charles Baudelaire", "title": "L'Albatros", "original_text": "Souvent, pour s'amuser, les hommes d'équipage / Prennent des albatros, vastes oiseaux des mers, / Le Poète est semblable au prince des nuées / Ses ailes de géant l'empêchent de marcher."},
    {"author": "Arthur Rimbaud", "title": "Le Bateau Ivre", "original_text": "Comme je descendais des Fleuves impassibles, / Je ne me sentis plus guidé par les haleurs: / Et dès lors, je me suis baigné dans le Poème / De la Mer, infusé d'astres, et lactescent."},
    {"author": "Paul Verlaine", "title": "Chanson d'Automne", "original_text": "Les sanglots longs / Des violons / De l'automne / Blessent mon coeur / D'une langueur / Monotone."},
    {"author": "Victor Hugo", "title": "Demain Des l'Aube", "original_text": "Demain, dès l'aube, à l'heure où blanchit la campagne, / Je partirai. Vois-tu, je sais que tu m'attends. / J'irai par la forêt, j'irai par la montagne."},
    {"author": "Rainer Maria Rilke", "title": "Herbsttag (Giorno d'Autunno)", "original_text": "Herr: es ist Zeit. Der Sommer war sehr groß. / Leg deinen Schatten auf die Sonnenuhren, / und auf den Fluren laß die Winde los."},
    {"author": "Johann Wolfgang von Goethe", "title": "Wanderers Nachtlied", "original_text": "Über allen Gipfeln / Ist Ruh, / In allen Wipfeln / Spürest du / Kaum einen Hauch; / Die Vögelein schweigen im Walde."},
    {"author": "Heinrich Heine", "title": "Die Lorelei", "original_text": "Ich weiß nicht, was soll es bedeuten, / Daß ich so traurig bin; / Ein Märchen aus alten Zeiten, / Das kommt mir nicht aus dem Sinn."},
    {"author": "Alexander Pushkin", "title": "Sera d'Inverno", "original_text": "The storm covers the sky with darkness, / whirling snow whirlwinds; / now like a beast it howls, / now it weeps like a child."},
    {"author": "Li Bai", "title": "Pensiero nella Notte Silenziosa", "original_text": "Before my bed, the moonlight gleams, / I wonder if it is frost upon the ground. / I lift my head to gaze at the bright moon, / I lower my head and think of home."},
    {"author": "Du Fu", "title": "Pioggia di Primavera nella Notte", "original_text": "Good rain knows its right season; / when spring comes, it brings life. / Following the wind, it steals softly into the night, / moistening all things without a sound."},
    {"author": "Wang Wei", "title": "Il Recinto dei Cervi", "original_text": "Empty mountain, no one in sight, / yet voices echo in the air. / Returning sunlight enters the deep forest / and shines again upon the green moss."},
    {"author": "Saffo", "title": "Tramontata e la Luna", "original_text": "Tramontata è la luna e le Pleiadi a mezzo della notte; / il tempo passa, e io dormo sola sotto il cielo d'argento."},
    {"author": "Catullo", "title": "Odi et Amo", "original_text": "Odi et amo. Quare id faciam, fortasse requiris. / Nescio, sed fieri sentio et excrucior."},
    {"author": "Rabindranath Tagore", "title": "Dove la Mente e Senza Paura", "original_text": "Where the mind is without fear and the head is held high; / Where knowledge is free; / Into that heaven of freedom, let my country awake."},
    {"author": "Kabir", "title": "Il Flauto dell'Infinito", "original_text": "The flute of the Infinite is played without ceasing, / and its sound is love. / When love renounces all limits, it reaches truth."},
    {"author": "Fernando Pessoa", "title": "Autopsicografia", "original_text": "O poeta é um fingidor. / Finge tão completamente / Que chega a fingir que é dor / A dor que deveras sente."},
    {"author": "William Butler Yeats", "title": "The Lake Isle of Innisfree", "original_text": "I will arise and go now, and go to Innisfree, / And a small cabin build there, of clay and wattles made: / And I shall have some peace there, for peace comes dropping slow."},
]

# ---------------------------------------------------------------------------
# Priority Custom Authors (Il Profeta di Gibran, Jodorowsky, Gurdjieff, Rumi)
# ---------------------------------------------------------------------------
CUSTOM_AUTHOR_SEEDS: List[Dict[str, str]] = [
    {"author": "Khalil Gibran", "title": "Il Profeta — Sull'Amore e sulla Libertà", "source": "the_prophet",
     "original_text": "When love beckons to you, follow him, though his ways are hard and steep. And when his wings enfold you yield to him, though the sword hidden among his pinions may wound you. Love gives naught but itself and takes naught but from itself. Love possesses not nor would it be possessed; for love is sufficient unto love."},
    {"author": "Khalil Gibran", "title": "Il Profeta — Sul Tempo e sull'Anima", "original_text": "You would measure time the measureless and the immeasurable. Yet the timeless in you is aware of life's timelessness, and knows that yesterday is but today's memory and tomorrow is today's dream.", "source": "the_prophet"},
    {"author": "Alejandro Jodorowsky", "title": "L'Atto Poetico e la Psicomagia", "source": "inspired_by",
     "original_text": "Guarire l'albero genealogico con un atto poetico: trasformare la ferita in simbolo, il peso degli antenati in ali leggere, camminare nel mondo come un tarocco vivente che sceglie la propria luce."},
    {"author": "G.I. Gurdjieff", "title": "Il Risveglio dal Sonno Meccanico", "source": "inspired_by",
     "original_text": "L'uomo dorme camminando, mosso da mille io che non si conoscono. Ricordare se stessi nel mezzo del rumore: fermare la macchina, osservare il respiro, accendere la presenza cosciente."},
    {"author": "Jalal al-Din Rumi", "title": "La Ferita e la Luce", "source": "inspired_by",
     "original_text": "The wound is the place where the Light enters you. You are not a drop in the ocean; you are the entire ocean in a single drop. Let the beauty of what you love be what you do."},
    {"author": "Khalil Gibran", "title": "Il Profeta — Sulla Ragione e la Passione", "source": "the_prophet",
     "original_text": "Your reason and your passion are the rudder and the sails of your seafaring soul. If either your sails or your rudder be broken, you can but toss and drift, or else be held at a standstill in mid-seas."},
    {"author": "Alejandro Jodorowsky", "title": "Il Sogno della Danza della Realtà", "source": "inspired_by",
     "original_text": "Non cercare la verità fuori di te: la realtà è una danza che chiede coraggio. Spezza la gabbia delle parole altrui e semina fiori dove c'era soltanto paura."},
    {"author": "G.I. Gurdjieff", "title": "I Tre Centri e la Presenza", "source": "inspired_by",
     "original_text": "Mente, cuore e corpo suonano spesso tre musiche diverse. Solo nello sforzo cosciente e nella sofferenza volontaria nasce l'unità dell'essere."},
]


def _log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)


_SEEN_POEMS: Set[str] = set()
_RECENT_AUTHORS: Deque[str] = collections.deque(maxlen=25)
_RECENT_TAGS: Deque[str] = collections.deque(maxlen=45)
_ANTHOLOGY_BAG: List[Dict[str, str]] = []
_STYLE_BAG: List[Dict[str, Any]] = []


def _norm_key(author: str, title: str) -> str:
    a = re.sub(r"[^a-z0-9]+", " ", author.lower()).strip()
    t = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return f"{a}::{t}"


def _norm_author(author: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", author.lower()).strip()


def _bootstrap_seen_from_disk() -> None:
    """Scan existing .md files in OUT_DIR so restarts NEVER repeat already-generated poems."""
    if not OUT_DIR.exists():
        return
    md_files = sorted(OUT_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime)
    for md in md_files:
        try:
            head = md.read_text(encoding="utf-8", errors="ignore")[:700]
        except Exception:
            continue
        title = ""
        author = ""
        for ln in head.splitlines():
            if ln.startswith("# ") and not title:
                title = ln[2:].strip()
                # Strip trailing "(Author)" if present
                title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
            elif ln.startswith("- **Autore**:"):
                m = re.search(r"`([^`]+)`", ln)
                if m:
                    author = m.group(1).strip()
        if author and title:
            _SEEN_POEMS.add(_norm_key(author, title))
            _RECENT_AUTHORS.append(_norm_author(author))
        for ln in head.splitlines():
            if ln.startswith("- **Genere / Esperimento**:"):
                m_tag = re.search(r"/\s*`([^`]+)`", ln)
                if m_tag:
                    _RECENT_TAGS.append(m_tag.group(1).strip())
                break
    _log(f"[DEDUP] Caricate {len(_SEEN_POEMS)} poesie già prodotte da disco (cooldown {len(_RECENT_AUTHORS)} autori, {len(_RECENT_TAGS)} generi)")


def _next_style(*, electronic_only: bool = False) -> Dict[str, Any]:
    """True shuffle bag over 72 genres or focused Electronic Session (Goa, Techno, House, Minimal, Modular Tekno)."""
    global _STYLE_BAG
    pool = ELECTRONIC_SESSION_STYLES if electronic_only else GENRE_LAB_STYLES
    if not _STYLE_BAG:
        _STYLE_BAG = list(pool)
        random.shuffle(_STYLE_BAG)
        mode_lbl = "ELECTRONIC SESSION (GOA/Techno/House/Minimal/Modular)" if electronic_only else "72 generi & mashup (no Metal)"
        _log(f"[SHUFFLE] Nuovo mazzo mescolato: {len(_STYLE_BAG)} stili [{mode_lbl}]!")
    # Prefer a style not in the last 45 generated tracks
    chosen_idx = None
    for idx, cand in enumerate(_STYLE_BAG):
        if cand["tag"] not in _RECENT_TAGS:
            chosen_idx = idx
            break
    if chosen_idx is None:
        chosen_idx = len(_STYLE_BAG) - 1
    style = dict(_STYLE_BAG.pop(chosen_idx))
    _RECENT_TAGS.append(style["tag"])
    # Weighted global reach: ~33% EN, ~33% IT, ~17% ES, ~17% FR
    style["language"] = random.choice(["en", "en", "it", "it", "es", "fr"])
    return style


def _fetch_poetrydb_poem() -> Dict[str, str] | None:
    """Fetch a unique poem from PoetryDB, respecting both seen-poem and 25-author cooldown."""
    for _ in range(15):
        try:
            proc = subprocess.run(
                ["curl", "-sS", "--max-time", "10", "https://poetrydb.org/random/1"],
                capture_output=True,
                text=True,
                timeout=12,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                continue
            arr = json.loads(proc.stdout)
            if isinstance(arr, list) and arr:
                p = arr[0]
                title = str(p.get("title") or "Untitled").strip()
                author = str(p.get("author") or "Unknown").strip()
                key = _norm_key(author, title)
                auth_norm = _norm_author(author)
                if key in _SEEN_POEMS or auth_norm in _RECENT_AUTHORS:
                    continue
                lines = [str(ln) for ln in (p.get("lines") or []) if str(ln).strip()]
                if 6 <= len(lines) <= 48:
                    _SEEN_POEMS.add(key)
                    _RECENT_AUTHORS.append(auth_norm)
                    return {
                        "title": title,
                        "author": author,
                        "original_text": "\n".join(lines[:36]),
                        "source": "poetrydb",
                    }
        except Exception:
            continue
    return None


def _next_anthology_poem() -> Dict[str, str] | None:
    """Draw a shuffled world-poetry masterpiece not yet generated."""
    global _ANTHOLOGY_BAG
    if not _ANTHOLOGY_BAG:
        _ANTHOLOGY_BAG = list(WORLD_POETRY_ANTHOLOGY)
        random.shuffle(_ANTHOLOGY_BAG)
    for _ in range(len(_ANTHOLOGY_BAG)):
        cand = _ANTHOLOGY_BAG.pop()
        key = _norm_key(cand["author"], cand["title"])
        auth_norm = _norm_author(cand["author"])
        if key in _SEEN_POEMS or auth_norm in _RECENT_AUTHORS:
            continue
        _SEEN_POEMS.add(key)
        _RECENT_AUTHORS.append(auth_norm)
        out = dict(cand)
        out["source"] = "world_anthology"
        return out
    return None


def _pick_next_poem(cycle: int) -> Dict[str, str]:
    """Priority custom authors first (Il Profeta di Gibran, Jodorowsky, Gurdjieff, Rumi), then Anthology + PoetryDB (never crashes)."""
    if cycle < len(CUSTOM_AUTHOR_SEEDS):
        cand = dict(CUSTOM_AUTHOR_SEEDS[cycle])
        key = _norm_key(cand["author"], cand["title"])
        _SEEN_POEMS.add(key)
        _RECENT_AUTHORS.append(_norm_author(cand["author"]))
        return cand

    prefer_world = (cycle % 2 == 0)
    if prefer_world:
        poem = _next_anthology_poem() or _fetch_poetrydb_poem()
    else:
        poem = _fetch_poetrydb_poem() or _next_anthology_poem()
    if poem:
        return poem
    # Crash-proof fallback: reset cooldown and cycle custom authors/anthology
    _RECENT_AUTHORS.clear()
    poem = _fetch_poetrydb_poem() or _next_anthology_poem()
    if poem:
        return poem
    cand = dict(CUSTOM_AUTHOR_SEEDS[cycle % len(CUSTOM_AUTHOR_SEEDS)])
    cand["title"] = f"{cand['title']} (Var. {cycle})"
    return cand


LANG_LABELS = {
    "it": "italiano",
    "en": "English",
    "fr": "français",
    "es": "español",
}


def _generate_lyrics_with_gemma(track: Dict[str, Any], *, short_electronic: bool = False) -> str:
    lang_label = LANG_LABELS.get(track["language"], "English")
    orig = str(track.get("original_text") or "").strip()
    vocal_hint = str(track.get("vocal_hint") or "expressive musical vocal")
    source_block = (
        f"ORIGINAL POEM ({track['title']} by {track['author']}):\n{orig}\n"
        if orig
        else f"Theme: {track['theme']}\n"
    )
    length_rule = (
        "- KEEP IT SHORT & HYPNOTIC: 6 to 10 short evocative lines total (with [Intro], [Verse], [Chorus], [Outro]) so the electronic synths and groove have plenty of space to breathe.\n"
        if short_electronic
        else "- 16 to 20 lines total, vivid and natural to sing/perform. Keep [Outro] very short (1-2 calm closing lines) so the track fades out smoothly.\n"
    )
    prompt = (
        f"Faithfully adapt/translate the following real poem into {lang_label} song lyrics "
        f"crafted for a {vocal_hint} ({track['family']} style).\n"
        f"{source_block}\n"
        "Strict rules:\n"
        "- Stay faithful to the original poem's concrete imagery, metaphors, and emotion.\n"
        "- Use exact section tags: [Intro], [Verse 1], [Chorus], [Verse 2], [Outro].\n"
        f"{length_rule}"
        "- NEVER mention BPM, beats, bassline, drums, instruments, or musical genres inside the lyrics.\n"
        "- NEVER include parenthetical stage directions like '(guitar solo)' or '(beat drops)'.\n"
        "- ZERO AI cliches (never write 'not just X but Y', 'non è solo', 'read that again', 'tapestry').\n"
        "- Output ONLY the lyrics with section tags, no commentary."
    )
    # 1. Try OMEN Gemma 4 26B (:8889) first
    try:
        m = json.loads(urllib.request.urlopen(OMEN_GEMMA_BASE + "/v1/models", timeout=5).read())["data"][0]["id"]
        payload = json.dumps({
            "model": m,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1100,
            "temperature": 0.85,
            "chat_template_kwargs": {"enable_thinking": False},
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(OMEN_GEMMA_BASE + "/v1/chat/completions", data=payload, headers={"Content-Type": "application/json"})
        data = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace"))
        text = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        cleaned_lines = [ln for ln in text.splitlines() if not (ln.strip().startswith("(") and ln.strip().endswith(")"))]
        text = "\n".join(cleaned_lines).strip()
        if len(text) >= 120 and "[" in text:
            return text
    except Exception as exc:
        _log(f"[OMEN-GEMMA26B-WARN] {track['slug']}: {exc} -> fallback Mac gemma4:12b")

    # 2. Clean fallback to Mac Ollama gemma4:12b (/api/chat think=False)
    payload = json.dumps({
        "model": "gemma4:12b",
        "messages": [{"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "options": {"num_predict": 900, "temperature": 0.85},
    }).encode("utf-8")
    req = urllib.request.Request(MAC_OLLAMA, data=payload, headers={"Content-Type": "application/json"})
    data = json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace"))
    text = str((data.get("message") or {}).get("content") or "").strip()
    cleaned_lines = [ln for ln in text.splitlines() if not (ln.strip().startswith("(") and ln.strip().endswith(")"))]
    text = "\n".join(cleaned_lines).strip()
    if len(text) >= 120 and "[" in text:
        return text
    raise RuntimeError(f"Gemma 4 did not return valid lyrics for {track['slug']}")


def _run_track(node_label: str, backend: str, base_url: str, track: Dict[str, Any]) -> None:
    mem = AestheticMemory()
    director = MultimodalDirector(memory=mem, music_backend=backend)
    client = AceMusicClient(base_url=base_url, backend=backend, timeout=60)
    ext = "mp3" if backend == "v1_flash" else "wav"

    slug = track["slug"]
    audio_path = OUT_DIR / f"{slug}.{ext}"
    md_path = OUT_DIR / f"{slug}.md"
    if audio_path.exists() and audio_path.stat().st_size > 100_000:
        _log(f"[{node_label}] [SKIP] {audio_path.name} già presente")
        return

    style = mem.register_style(
        slug,
        family=track["family"],
        subgenre=track["subgenre"],
        bpm=track["bpm"],
        language=track["language"],
    )
    _log(f"[{node_label}] [LYRICS] {slug} | {track['family'].upper()} ({track['tag']}) | {track['author']}...")
    lyrics = _generate_lyrics_with_gemma(track, short_electronic=bool(track.get("short_electronic")))
    brief = ArtworkBrief(
        title=track["title"],
        theme=track["theme"],
        source_author=track["author"],
        public_domain=True,
        lyrics=lyrics,
        language=track["language"],
    )
    plan = director.build_plan(brief, style=style)
    orig_md = (
        f"\n## Poesia Originale ({track['author']})\n\n```\n{track['original_text']}\n```\n"
        if track.get("original_text")
        else ""
    )
    md_path.write_text(
        f"# {track['title']}\n\n"
        f"- **Autore**: `{track['author']}` (`{track.get('source', 'world')}`)\n"
        f"- **Nodo**: `{node_label}` (`{backend}`)\n"
        f"- **Genere / Esperimento**: `{track['family']}` / `{track['tag']}` — {track['subgenre']}\n"
        f"- **Lingua**: `{track['language']}` · **BPM**: `{track['bpm']}`\n"
        f"- **TensionArc Score**: `{plan.arc_report.score}` · **Sillabe medie/barra**: `{plan.avg_syllables_per_line}`\n"
        f"- **Slop rilevato**: `{list(plan.slop_hits) or 'nessuno'}`\n"
        f"- **Prompt Cover (ComfyUI)**: `{plan.visual_prompt}`\n"
        f"{orig_md}\n"
        f"## Testo Adattato\n\n{lyrics}\n",
        encoding="utf-8",
    )
    _log(f"[{node_label}] [MUSIC] Invio {slug} ({track['bpm']} BPM, {track['tag']}, arc={plan.arc_report.score})...")
    try:
        req = MusicRequest(
            caption=track["subgenre"],
            lyrics=lyrics,
            language=track["language"],
            bpm=track["bpm"],
            duration=120.0 if backend == "ace_step_1_5" else None,
            streaming=(backend == "v1_flash"),
            workspace="default",
        )
        res = client.generate_and_download(req, audio_path, poll_interval_s=6.0, max_wait_s=600.0)
        if res.status == "complete" and audio_path.exists():
            mb = audio_path.stat().st_size / 1_000_000
            _log(f"[{node_label}] [OK] ✓ Salvata {audio_path.name} ({mb:.2f} MB)")
        else:
            _log(f"[{node_label}] [ERR] {slug}: status={res.status} err={res.error}")
    except Exception as exc:
        _log(f"[{node_label}] [ERR] {slug}: {exc}")


def main() -> int:
    continuous = "--continuous" in sys.argv
    electronic_session = "--electronic-session" in sys.argv
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _bootstrap_seen_from_disk()
    pool_count = len(ELECTRONIC_SESSION_STYLES) if electronic_session else len(GENRE_LAB_STYLES)
    _log(
        f"=== AVVIO {'ELECTRONIC SESSION' if electronic_session else 'GENRE & MASHUP LAB'} "
        f"({pool_count} stili, {len(WORLD_POETRY_ANTHOLOGY)} poeti mondiali + PoetryDB, continuous={continuous}) ==="
    )

    cycle = 0
    while True:
        style_cfg = _next_style(electronic_only=electronic_session)
        poem = _pick_next_poem(cycle)
        ts = time.strftime("%H%M%S")
        author_slug = re.sub(r"[^a-z0-9]+", "_", poem["author"].lower()).strip("_")[:14]
        gen_track = {
            "slug": f"lab_{cycle + 1:03d}_{ts}_{style_cfg['tag']}_{author_slug}_{style_cfg['language']}",
            "title": f"{poem['title']} ({poem['author']})",
            "author": poem["author"],
            "source": poem.get("source", "world"),
            "language": style_cfg["language"],
            "family": style_cfg["family"],
            "tag": style_cfg["tag"],
            "subgenre": style_cfg["subgenre"],
            "vocal_hint": style_cfg["vocal_hint"],
            "bpm": style_cfg["bpm"],
            "short_electronic": electronic_session,
            "theme": f"{poem['title']} by {poem['author']}",
            "original_text": poem["original_text"],
        }
        _run_track("ASUS-V1-FLASH", "v1_flash", ASUS_ACE_URL, gen_track)
        cycle += 1
        if not continuous:
            break
        time.sleep(5)

    _log("=== SESSIONE COMPLETATA ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
