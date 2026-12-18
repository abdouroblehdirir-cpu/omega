/* Ω OMEGA - 2026 — front-end engine. No dependencies. */
'use strict';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const app = $('#app');
  const PAGE = document.body.dataset.page || 'home';
  const PAGES = ['home', 'predictions', 'performance', 'methodology', 'about'];
  const HREF = { home: 'index.html', predictions: 'prediction-center.html', performance: 'performance.html', methodology: 'methodology.html', about: 'about.html' };
  const EAT = 'Africa/Nairobi';
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let lang = localStorage.getItem('omega-lang') === 'fr' ? 'fr' : 'en';
  let DATA = null;
  const state = { date: todayEAT(), competition: '', safeOnly: false, liveOpen: false, newsOpen: false, limit: 12 };

  const META = {
    home: { title: { en: 'Ω OMEGA - 2026 — The game, measured.', fr: 'Ω OMEGA - 2026 — Le jeu, mesuré.' }, desc: { en: 'OMEGA — a black and white football match engine. Every sourced fixture, measured daily in East Africa Time.', fr: 'OMEGA — un moteur de matchs de football en noir et blanc. Chaque rencontre sourcée, mesurée chaque jour en heure d’Afrique de l’Est.' } },
    predictions: { title: { en: 'Prediction Centre — Ω OMEGA - 2026', fr: 'Centre de prédictions — Ω OMEGA - 2026' }, desc: { en: 'Every day, every sourced football fixture, every market probability, in East Africa Time.', fr: 'Chaque jour, chaque rencontre sourcée, chaque marché, en heure d’Afrique de l’Est.' } },
    performance: { title: { en: 'Performance — Ω OMEGA - 2026', fr: 'Performance — Ω OMEGA - 2026' }, desc: { en: 'Every published forecast settled by the final score. No backfilling.', fr: 'Chaque prévision publiée, réglée par le score final. Aucun remplissage rétroactif.' } },
    methodology: { title: { en: 'Methodology — Ω OMEGA - 2026', fr: 'Méthodologie — Ω OMEGA - 2026' }, desc: { en: 'The source, the 12 statistical views, the Poisson grid, all 24 markets, coverage and limits.', fr: 'La source, les 12 vues statistiques, la grille de Poisson, les 24 marchés, la couverture et les limites.' } },
    about: { title: { en: 'About — Ω OMEGA - 2026', fr: 'À propos — Ω OMEGA - 2026' }, desc: { en: 'About OMEGA — a quiet, free, black and white machine for the loud game.', fr: 'À propos d’OMEGA — une machine calme, libre, en noir et blanc, pour un jeu bruyant.' } }
  };

  const T = {
    en: {
      langCode: 'en', langToggle: 'EN / FR', openMenu: 'Open menu', closeMenu: 'Close menu', skip: 'Skip to content',
      brandSub: 'FOOTBALL, MEASURED',
      navHome: 'Home', navPredictions: 'Prediction Center', navPerformance: 'Performance', navMethodology: 'Methodology', navAbout: 'About',
      footerTagline: 'A black-and-white machine for a loud game. Every sourced fixture, measured in East Africa Time.',
      footerColNavigate: 'Navigate', footerColEngine: 'The engine', footerColSystem: 'System',
      footerData: 'DATA STATUS', footerSource: 'Source: public match feed + RSS', footerFree: 'Free. No account. No paywall.', footerAuto: 'Refreshes automatically every 30 minutes.', footerLinkMethod: 'How it measures', footerLinkPerf: 'Open record', footerLinkCenter: 'Match board',
      footerRights: 'Ω OMEGA - 2026 / ALL MEASUREMENTS, NOT PROMISES', footerTime: 'EAST AFRICA TIME (UTC+3)', footerRuntime: 'PIXEL + ASCII / EN + FR', footerStatusLoading: 'FETCHING DATA', footerStatusReady: 'DATA READY', footerStatusError: 'DATA UNAVAILABLE',
      marquee: ['Ω OMEGA - 2026', 'EVERY MATCH', 'EVERY DAY', 'EAT UTC+3', 'BLACK & WHITE', '12 STATISTICAL VIEWS', '24 MARKETS'],
      footNote: 'Probabilities, not promises. Nothing backfilled. Nothing simulated.',
      homeEyebrow: 'Ω / GLOBAL FOOTBALL ENGINE',
      homeLine1: 'The game,', homeLine2: 'measured.',
      homeIntro: 'One transparent engine. Every sourced fixture. Published daily in black and white, in East Africa Time.',
      homeCta: 'Prediction Center', homeHeroNote: 'Daily · EAT (UTC+3) · free', scroll: 'Scroll',
      todayEyebrow: "01 / TODAY'S PREDICTION STATISTICS", todayTitle: 'Today, counted.', todayMeta: 'Snapshot',
      statMatches: 'Matches', statFixtures: 'Fixtures', statHit: 'Hit', statMiss: 'Miss',
      statMatchesNote: 'pre-match forecasts generated', statFixturesNote: 'fixtures sourced today', statHitNote: 'top picks won today', statMissNote: 'top picks lost today',
      safestTitle: "Today's Safest Picks", safestNote: 'Fully modelled · highest confidence core market', safestMore: 'Open all {n} eligible picks in Prediction Centre',
      newsTitle: "Today's matches news", newsNote: 'Independent football headlines from public RSS feeds',
      noPicks: 'No fully modelled fixture crosses the safety threshold today. Nothing is padded or invented.',
      noNews: 'No current news items were retrieved. The feed retries on the next refresh.',
      brandSubline: 'The game, measured. Every match, every day, in black and white.',
      brandEndNote: 'Ω / END OF TRANSMISSION',
      backTop: 'Back to top',
      predEyebrow: 'SECTION LABEL / PREDICTION CENTRE',
      predLine1: 'Every day.', predLine2: 'Every match prediction.',
      predIntro: 'All fixtures and every single match across countries. Open the calendar to pick any day and see all its predictions. Toggle the live board and the news feed right here.',
      ctlCalendar: '01 / Calendar', ctlLeague: '02 / All leagues & competitions', ctlSafe: '03 / Safest Picks',
      allCompetitions: 'All leagues & competitions', prevDay: 'Previous day', nextDay: 'Next day', today: 'Today', safeChip: 'Safest picks only', liveChip: 'Live board', newsChip: 'News feed',
      todayStripTitle: "Today's fixtures / individual entries", todayStripMeta: 'Tap an entry to open it', todayStripEmpty: 'No today entries in the archive yet.',
      boardTitle: 'Global Matches Predictions Calendar',
      boardMeta: '{pred} predictions · {full} full · {base} baseline · {fix} sourced fixtures',
      loadMore: 'Show more fixtures', showing: 'Showing {a} of {b}',
      liveTitle: 'Live board', liveCount: '{n} live', noLive: 'No live matches reported by the source for this date.',
      feedTitle: 'News feed', feedCount: '{n} notes', noDay: 'No published forecasts for this date. The archive starts on {start}. OMEGA never backfills a forecast.',
      noFiltered: 'No fixture matches this filter on {date}. Choose another day or clear the competition.',
      searchPlaceholder: 'Search team',
      kickoff: 'EAT', topPick: 'Top pick', modelProb: 'model probability', expectedGoals: 'Expected goals', topScores: 'Top scorelines',
      coverage: 'Coverage', covFull: 'Both teams · all markets', covBase: 'Baseline model', allMarkets: 'All markets', marketsCount: '{n} markets',
      noTopPick: 'No core pick', ft: 'Full-time', upcoming: 'Pre-match', live: 'Live', fixtureId: 'Fixture',
      homeWinRate: 'Home win rate', awayWinRate: 'Away win rate', earlySchema: 'Early-schema forecast: {n} markets were published before kick-off for this match.',
      liveNote: 'Live status comes from the public feed. No pre-match forecast is shown as a live prediction.',
      resultHit: 'Top pick hit', resultMiss: 'Top pick missed', resultPending: 'Settled at full-time',
      perfEyebrow: 'SECTION 03 / PERFORMANCE', perfLine1: 'The record,', perfLine2: 'as it happened.',
      perfIntro: 'Every prediction published before kick-off, then settled by the final score. The record starts when a fixture is first published and is never backfilled.',
      perfSettled: 'Settled', perfRate: 'Top-pick hit rate', perfHits: 'Hits', perfMisses: 'Misses', perfSettledNote: 'top picks resolved', perfRateNote: 'all settled top picks', perfHitsNote: 'won at full-time', perfMissesNote: 'lost at full-time',
      perfChartTitle: 'Cumulative accuracy', perfChartMeta: 'Last 30 settled days / daily + cumulative', legendCumulative: 'Cumulative', legendDaily: 'Daily',
      perfMarketTitle: 'Hit rate by market', perfMarketMeta: 'Every settled forecast, market by market', colMarket: 'Market', colSettled: 'Settled', colHits: 'Hits', colRate: 'Rate',
      perfCalTitle: 'Confidence calibration', perfCalMeta: 'Top-pick probability vs outcome', perfCalSettled: '{n} settled',
      perfRecentTitle: 'Recently settled', perfRecentMeta: 'Final scores / top pick', perfRaw: 'Open raw ledger JSON', perfRawNote: 'Brier {b} · Log loss {l} · Last reconciliation {t}',
      perfEmpty: 'No top picks are settled yet. OMEGA will not show a record until real forecasts resolve.',
      perfSample: 'A hit rate is a measurement, not a promise. A small sample can move sharply.',
      perfToday: 'Today: {h} hits, {m} misses.',
      methodEyebrow: 'SECTION 04 / METHODOLOGY', methodLine1: 'One engine.', methodLine2: 'Stated plainly.',
      methodIntro: 'No black box and no invented consensus. Here is exactly what OMEGA reads, computes and publishes.',
      methodPipeline: 'THE PIPELINE / CURRENT SAMPLE',
      methodStep1Title: 'The source', methodStep1: 'Fixtures, live status and final scores come from the public LiveScore football feed: every soccer fixture it carries, across every competition it lists. News comes from BBC Sport, Sky Sports and The Guardian RSS feeds. Nothing is typed by hand, and no result is edited.',
      methodStep2Title: 'The history', methodStep2: 'OMEGA reads {n} completed matches from the last 180 days. Every team gets an attack rate and a defence rate, split by venue when the sample allows. Sparse samples are shrunk toward the competition and global goal averages with an empirical-Bayes prior weight of {w}.',
      methodStep3Title: 'The twelve views', methodStep3: 'Each forecast averages twelve deterministic statistical views: six lookback windows ({windows} days) times two venue treatments (overall form and home/away form). The home edge is auto-calibrated from the current goal sample (home factor {hf}, away factor {af}). These are statistical views, not twelve frontier AI systems.',
      methodStep4Title: 'The goals grid', methodStep4: 'The blended attack and defence rates give an expected goal count for each side. A Poisson scoreline distribution, zero to ten goals per side, is normalised into a full probability grid.',
      methodStep5Title: 'The markets', methodStep5: 'OMEGA reads {m} markets from that grid: result, double chance, draw no bet, both teams to score, totals at 1.5, 2.5, 3.5 and 4.5, team totals, clean sheets, plus the three most likely scorelines. The top pick is the highest-probability market among the {c} core markets.',
      methodStep6Title: 'Coverage', methodStep6: 'A fixture is fully covered when both teams have at least five overall matches and at least two venue-specific matches in the 180-day window. When one side is missing, the model falls back to league and global priors and marks the card Baseline model. Every sourced pre-match fixture still gets a forecast. Only fully covered fixtures are eligible for Safest Picks.',
      methodStep7Title: 'Settlement', methodStep7: 'Every forecast is stored in a public ledger with its first publication time. It settles, market by market, from the final score. Only forecasts stored before kick-off count. Nothing is backfilled, and draws on draw-no-bet markets are excluded as pushes.',
      methodStep8Title: 'Automation and limits', methodStep8: 'A GitHub Actions workflow fetches, models, validates, commits and deploys automatically every 30 minutes. No odds feed, injury feed or lineup feed is included. Football is noisy: a 70% pick still loses three times in ten. This is not betting advice.',
      methodLimitsTitle: 'What OMEGA does not claim', methodLimits1: 'It does not claim a panel of 12 frontier AI systems or 1,000 black-box models. It runs twelve documented statistical views and one transparent goals model.',
      methodLimits2: 'It does not claim risk-free picks, guaranteed accuracy, profit or a positive expected value. No bookmaker prices are read.',
      methodLimits3: 'Coverage depends on the public feed. A single public source is not independent verification.',
      methodSourcesTitle: 'Sources and attribution', methodSources: 'Match data: LiveScore public API. Headlines: BBC Sport, Sky Sports, The Guardian. Built as a free static site for GitHub Pages.',
      aboutEyebrow: 'SECTION 05 / ABOUT', aboutLine1: 'A quiet machine', aboutLine2: 'for a loud game.',
      aboutIntro: 'OMEGA is a black-and-white reading of football: fixtures, probabilities and a record that is allowed to be wrong.',
      aboutQuote: 'Less noise. More evidence.',
      aboutWhatTitle: 'What it is', aboutWhat: 'OMEGA is an independent football analytics project. Every sourced fixture the public feed carries, one transparent engine, every market, published daily in East Africa Time.',
      aboutNameTitle: 'The name', aboutName: 'Ω is the last letter of the Greek alphabet: the end of the measurement, the point where the numbers stop and the match begins.',
      aboutPrinciplesTitle: 'Principles', aboutP1: 'Black and white only. No colour, no ornament, no photography.', aboutP2: 'One engine, stated plainly. No invented consensus, no invented panels.', aboutP3: 'Nothing backfilled. The record starts the day OMEGA starts.', aboutP4: 'Free to read. No account, no paywall, no odds, no advertising.', aboutP5: 'Bilingual, English and French, with every time in EAT.', aboutP6: 'Automated end to end: fetch, model, publish, settle.',
      aboutHowTitle: 'How to read it', aboutHow1: 'Kick-off is always shown in East Africa Time (UTC+3).', aboutHow2: 'Coverage tells you whether both teams were modelled from their own history or from a baseline prior.', aboutHow3: 'Confidence is the model’s own probability for the pick shown beside it.', aboutHow4: 'Hit and miss are settled results, never projections.',
      aboutNotTitle: 'Not advice', aboutNot: 'Nothing here is betting advice, and no number here guarantees a result. If you gamble, gamble only what you can lose.',
      aboutCtaCenter: 'Prediction Centre', aboutCtaMethod: 'Methodology',
      m_home: 'Home win', m_draw: 'Draw', m_away: 'Away win', m_dc1x: 'Home or draw', m_dc12: 'Home or away', m_dcx2: 'Draw or away',
      m_dnb_home: 'Home draw no bet', m_dnb_away: 'Away draw no bet', m_btts: 'Both teams to score', m_btts_no: 'Both teams not to score',
      m_over15: 'Over 1.5 goals', m_under15: 'Under 1.5 goals', m_over25: 'Over 2.5 goals', m_under25: 'Under 2.5 goals',
      m_over35: 'Over 3.5 goals', m_under35: 'Under 3.5 goals', m_over45: 'Over 4.5 goals', m_under45: 'Under 4.5 goals',
      m_home_over05: 'Home over 0.5', m_home_over15: 'Home over 1.5', m_away_over05: 'Away over 0.5', m_away_over15: 'Away over 1.5',
      m_home_cs: 'Home clean sheet', m_away_cs: 'Away clean sheet',
      g_result: 'Result / double chance', g_goals: 'Goals', g_teams: 'Team totals / clean sheets', g_btts: 'Both teams / draw no bet',
      errorTitle: 'The engine could not load its published data.', errorBody: 'The public data snapshot is unavailable or still building. Try again in a moment.', retry: 'Retry'
    },
    fr: {
      langCode: 'fr', langToggle: 'FR / EN', openMenu: 'Ouvrir le menu', closeMenu: 'Fermer le menu', skip: 'Aller au contenu',
      brandSub: 'LE FOOTBALL, MESURÉ',
      navHome: 'Accueil', navPredictions: 'Centre de prédictions', navPerformance: 'Performance', navMethodology: 'Méthodologie', navAbout: 'À propos',
      footerTagline: 'Une machine en noir et blanc pour un jeu bruyant. Chaque rencontre sourcée, mesurée en heure d’Afrique de l’Est.',
      footerColNavigate: 'Naviguer', footerColEngine: 'Le moteur', footerColSystem: 'Système',
      footerData: 'ÉTAT DES DONNÉES', footerSource: 'Source : flux public de matchs + RSS', footerFree: 'Gratuit. Sans compte. Sans paywall.', footerAuto: 'Actualisation automatique toutes les 30 minutes.', footerLinkMethod: 'Comment ça mesure', footerLinkPerf: 'Voir le bilan', footerLinkCenter: 'Tableau des matchs',
      footerRights: 'Ω OMEGA - 2026 / DES MESURES, PAS DES PROMESSES', footerTime: 'HEURE D’AFRIQUE DE L’EST (UTC+3)', footerRuntime: 'PIXEL + ASCII / EN + FR', footerStatusLoading: 'CHARGEMENT DES DONNÉES', footerStatusReady: 'DONNÉES PRÊTES', footerStatusError: 'DONNÉES INDISPONIBLES',
      marquee: ['Ω OMEGA - 2026', 'CHAQUE MATCH', 'CHAQUE JOUR', 'EAT UTC+3', 'NOIR & BLANC', '12 VUES STATISTIQUES', '24 MARCHÉS'],
      footNote: 'Des probabilités, pas des promesses. Rien n’est rempli rétroactivement. Rien n’est simulé.',
      homeEyebrow: 'Ω / MOTEUR MONDIAL DE FOOTBALL',
      homeLine1: 'Le jeu,', homeLine2: 'mesuré.',
      homeIntro: 'Un moteur transparent. Chaque rencontre sourcée. Publié chaque jour en noir et blanc, en heure d’Afrique de l’Est.',
      homeCta: 'Centre de prédictions', homeHeroNote: 'Chaque jour · EAT (UTC+3) · gratuit', scroll: 'Défiler',
      todayEyebrow: '01 / STATISTIQUES DE PRÉDICTION DU JOUR', todayTitle: 'Aujourd’hui, en chiffres.', todayMeta: 'Instantané',
      statMatches: 'Matchs', statFixtures: 'Rencontres', statHit: 'Réussites', statMiss: 'Échecs',
      statMatchesNote: 'prévisions d’avant-match générées', statFixturesNote: 'rencontres sourcées aujourd’hui', statHitNote: 'meilleurs choix gagnés aujourd’hui', statMissNote: 'meilleurs choix perdus aujourd’hui',
      safestTitle: 'Les choix les plus sûrs du jour', safestNote: 'Entièrement modélisé · meilleur marché central par confiance', safestMore: 'Ouvrir les {n} choix éligibles dans le Centre de prédictions',
      newsTitle: 'Actualités des matchs du jour', newsNote: 'Titres indépendants issus de flux RSS publics',
      noPicks: 'Aucune rencontre entièrement modélisée ne dépasse le seuil de sûreté aujourd’hui. Rien n’est gonflé ni inventé.',
      noNews: 'Aucune actualité récupérée. Le flux réessaiera au prochain rafraîchissement.',
      brandSubline: 'Le jeu, mesuré. Chaque match, chaque jour, en noir et blanc.',
      brandEndNote: 'Ω / FIN DE TRANSMISSION',
      backTop: 'Retour en haut',
      predEyebrow: 'LIBELLÉ DE SECTION / CENTRE DE PRÉDICTIONS',
      predLine1: 'Chaque jour.', predLine2: 'Chaque match prédit.',
      predIntro: 'Toutes les rencontres et chaque match, pays par pays. Ouvrez le calendrier pour choisir un jour et voir ses prédictions. Affichez le direct et le fil d’actualités ici même.',
      ctlCalendar: '01 / Calendrier', ctlLeague: '02 / Tous les championnats et compétitions', ctlSafe: '03 / Choix les plus sûrs',
      allCompetitions: 'Tous les championnats et compétitions', prevDay: 'Jour précédent', nextDay: 'Jour suivant', today: 'Aujourd’hui', safeChip: 'Choix les plus sûrs', liveChip: 'Tableau du direct', newsChip: 'Fil d’actualités',
      todayStripTitle: 'Rencontres du jour / entrées individuelles', todayStripMeta: 'Touchez une entrée pour l’ouvrir', todayStripEmpty: 'Aucune entrée du jour dans l’archive.',
      boardTitle: 'Calendrier mondial des prédictions',
      boardMeta: '{pred} prédictions · {full} complètes · {base} de base · {fix} rencontres sourcées',
      loadMore: 'Afficher plus de rencontres', showing: '{a} sur {b} affichées',
      liveTitle: 'Tableau du direct', liveCount: '{n} en direct', noLive: 'Aucun match en direct signalé par la source pour cette date.',
      feedTitle: 'Fil d’actualités', feedCount: '{n} notes', noDay: 'Aucune prévision publiée pour cette date. L’archive commence le {start}. OMEGA ne remplit jamais une prédiction rétroactivement.',
      noFiltered: 'Aucune rencontre ne correspond à ce filtre le {date}. Choisissez un autre jour ou effacez la compétition.',
      searchPlaceholder: 'Chercher une équipe',
      kickoff: 'EAT', topPick: 'Meilleur choix', modelProb: 'probabilité du modèle', expectedGoals: 'Buts attendus', topScores: 'Scores les plus probables',
      coverage: 'Couverture', covFull: 'Les deux équipes · tous les marchés', covBase: 'Modèle de base', allMarkets: 'Tous les marchés', marketsCount: '{n} marchés',
      noTopPick: 'Aucun choix central', ft: 'Terminé', upcoming: 'Avant-match', live: 'Direct', fixtureId: 'Rencontre',
      homeWinRate: 'Probabilité victoire domicile', awayWinRate: 'Probabilité victoire extérieur', earlySchema: 'Prévision d’ancien format : {n} marchés publiés avant le coup d’envoi pour ce match.',
      liveNote: 'Le statut direct vient du flux public. Aucune prévision d’avant-match n’est présentée comme une prédiction en direct.',
      resultHit: 'Meilleur choix réussi', resultMiss: 'Meilleur choix manqué', resultPending: 'Réglé à la fin du match',
      perfEyebrow: 'SECTION 03 / PERFORMANCE', perfLine1: 'Le bilan,', perfLine2: 'tel qu’il s’est produit.',
      perfIntro: 'Chaque prédiction publiée avant le coup d’envoi, puis réglée par le score final. Le bilan commence quand une rencontre est publiée pour la première fois et n’est jamais rempli rétroactivement.',
      perfSettled: 'Réglés', perfRate: 'Taux de réussite', perfHits: 'Réussites', perfMisses: 'Échecs', perfSettledNote: 'meilleurs choix résolus', perfRateNote: 'tous les meilleurs choix réglés', perfHitsNote: 'gagnés à la fin du match', perfMissesNote: 'perdus à la fin du match',
      perfChartTitle: 'Précision cumulée', perfChartMeta: 'Les 30 derniers jours réglés / quotidien + cumulé', legendCumulative: 'Cumulé', legendDaily: 'Quotidien',
      perfMarketTitle: 'Taux de réussite par marché', perfMarketMeta: 'Chaque prévision réglée, marché par marché', colMarket: 'Marché', colSettled: 'Réglés', colHits: 'Réussites', colRate: 'Taux',
      perfCalTitle: 'Calibration de la confiance', perfCalMeta: 'Probabilité du meilleur choix vs résultat', perfCalSettled: '{n} réglés',
      perfRecentTitle: 'Récemment réglés', perfRecentMeta: 'Scores finaux / meilleur choix', perfRaw: 'Ouvrir le registre JSON brut', perfRawNote: 'Brier {b} · Log loss {l} · Dernier rapprochement {t}',
      perfEmpty: 'Aucun meilleur choix n’est encore réglé. OMEGA n’affichera pas de bilan avant que de vraies prévisions aboutissent.',
      perfSample: 'Un taux de réussite est une mesure, pas une promesse. Un petit échantillon peut bouger fortement.',
      perfToday: 'Aujourd’hui : {h} réussites, {m} échecs.',
      methodEyebrow: 'SECTION 04 / MÉTHODOLOGIE', methodLine1: 'Un moteur.', methodLine2: 'Dit simplement.',
      methodIntro: 'Pas de boîte noire et aucun consensus inventé. Voici exactement ce qu’OMEGA lit, calcule et publie.',
      methodPipeline: 'LE PIPELINE / ÉCHANTILLON ACTUEL',
      methodStep1Title: 'La source', methodStep1: 'Les rencontres, le statut direct et les scores finaux viennent du flux public LiveScore : chaque match de football qu’il diffuse, dans chaque compétition listée. Les actualités viennent des flux RSS de BBC Sport, Sky Sports et The Guardian. Rien n’est saisi à la main, aucun résultat n’est modifié.',
      methodStep2Title: 'L’historique', methodStep2: 'OMEGA lit {n} matchs terminés sur les 180 derniers jours. Chaque équipe reçoit un taux d’attaque et un taux de défense, séparés par lieu quand l’échantillon le permet. Les petits échantillons sont ramenés vers les moyennes de compétition et mondiales avec un a priori bayésien empirique de poids {w}.',
      methodStep3Title: 'Les douze vues', methodStep3: 'Chaque prévision moyenne douze vues statistiques déterministes : six fenêtres de rappel ({windows} jours) fois deux traitements du lieu (forme globale et forme domicile/extérieur). L’avantage du terrain est auto-calibré sur l’échantillon de buts courant (facteur domicile {hf}, facteur extérieur {af}). Ce sont des vues statistiques, pas douze systèmes d’IA de pointe.',
      methodStep4Title: 'La grille de buts', methodStep4: 'Les taux d’attaque et de défense combinés donnent un nombre de buts attendus pour chaque camp. Une distribution de Poisson, de zéro à dix buts par équipe, est normalisée en une grille complète de probabilités.',
      methodStep5Title: 'Les marchés', methodStep5: 'OMEGA lit {m} marchés sur cette grille : résultat, double chance, draw no bet, les deux équipes marquent, totaux à 1,5, 2,5, 3,5 et 4,5, totaux d’équipe, clean sheets, plus les trois scores les plus probables. Le meilleur choix est le marché le plus probable parmi les {c} marchés centraux.',
      methodStep6Title: 'La couverture', methodStep6: 'Une rencontre est entièrement couverte quand les deux équipes ont au moins cinq matchs au total et au moins deux matchs par lieu sur la fenêtre de 180 jours. Si un camp manque, le modèle retombe sur les a priori de ligue et mondiaux et marque la carte Modèle de base. Chaque rencontre sourcée d’avant-match reçoit quand même une prévision. Seules les rencontres entièrement couvertes sont éligibles aux Choix les plus sûrs.',
      methodStep7Title: 'Le règlement', methodStep7: 'Chaque prévision est stockée dans un registre public avec sa première heure de publication. Elle est réglée, marché par marché, à partir du score final. Seules les prévisions stockées avant le coup d’envoi comptent. Rien n’est rempli rétroactivement, et les matchs nuls sur le draw-no-bet sont exclus comme égalités.',
      methodStep8Title: 'Automatisation et limites', methodStep8: 'Un workflow GitHub Actions récupère, modélise, valide, valide en commit et déploie automatiquement toutes les 30 minutes. Aucun flux de cotes, de blessures ou de compositions n’est inclus. Le football est bruité : un choix à 70 % perd encore trois fois sur dix. Ceci n’est pas un conseil de pari.',
      methodLimitsTitle: 'Ce qu’OMEGA ne prétend pas', methodLimits1: 'Il ne prétend pas faire tourner un panel de 12 systèmes d’IA de pointe ni 1 000 modèles boîtes noires. Il exécute douze vues statistiques documentées et un modèle de buts transparent.',
      methodLimits2: 'Il ne promet pas de choix sans risque, une précision garantie, un profit ou une espérance positive. Aucune cote de bookmaker n’est lue.',
      methodLimits3: 'La couverture dépend du flux public. Une source publique unique n’est pas une vérification indépendante.',
      methodSourcesTitle: 'Sources et attribution', methodSources: 'Données de match : API publique LiveScore. Titres : BBC Sport, Sky Sports, The Guardian. Construit comme site statique gratuit pour GitHub Pages.',
      aboutEyebrow: 'SECTION 05 / À PROPOS', aboutLine1: 'Une machine calme', aboutLine2: 'pour un jeu bruyant.',
      aboutIntro: 'OMEGA est une lecture en noir et blanc du football : des rencontres, des probabilités et un bilan qui a le droit d’être faux.',
      aboutQuote: 'Moins de bruit. Plus de preuves.',
      aboutWhatTitle: 'Ce que c’est', aboutWhat: 'OMEGA est un projet indépendant d’analyse de football. Chaque rencontre sourcée du flux public, un moteur transparent, chaque marché, publié chaque jour en heure d’Afrique de l’Est.',
      aboutNameTitle: 'Le nom', aboutName: 'Ω est la dernière lettre de l’alphabet grec : la fin de la mesure, le point où les chiffres s’arrêtent et où le match commence.',
      aboutPrinciplesTitle: 'Principes', aboutP1: 'Noir et blanc uniquement. Pas de couleur, pas d’ornement, pas de photographie.', aboutP2: 'Un moteur, dit simplement. Aucun consensus inventé, aucun panel inventé.', aboutP3: 'Rien de rempli rétroactivement. Le bilan commence le jour où OMEGA commence.', aboutP4: 'Gratuit. Sans compte, sans paywall, sans cotes, sans publicité.', aboutP5: 'Bilingue, anglais et français, avec chaque heure en EAT.', aboutP6: 'Automatisé de bout en bout : récupérer, modéliser, publier, régler.',
      aboutHowTitle: 'Comment le lire', aboutHow1: 'Le coup d’envoi est toujours affiché en heure d’Afrique de l’Est (UTC+3).', aboutHow2: 'La couverture indique si les deux équipes ont été modélisées depuis leur propre historique ou depuis un a priori de base.', aboutHow3: 'La confiance est la probabilité du modèle pour le choix affiché à côté.', aboutHow4: 'Réussite et échec sont des résultats réglés, jamais des projections.',
      aboutNotTitle: 'Pas un conseil', aboutNot: 'Rien ici n’est un conseil de pari, et aucun chiffre ne garantit un résultat. Si vous jouez, ne misez que ce que vous pouvez perdre.',
      aboutCtaCenter: 'Centre de prédictions', aboutCtaMethod: 'Méthodologie',
      m_home: 'Victoire domicile', m_draw: 'Match nul', m_away: 'Victoire extérieur', m_dc1x: 'Domicile ou nul', m_dc12: 'Domicile ou extérieur', m_dcx2: 'Nul ou extérieur',
      m_dnb_home: 'Domicile draw no bet', m_dnb_away: 'Extérieur draw no bet', m_btts: 'Les deux équipes marquent', m_btts_no: 'Les deux équipes ne marquent pas',
      m_over15: 'Plus de 1,5 but', m_under15: 'Moins de 1,5 but', m_over25: 'Plus de 2,5 buts', m_under25: 'Moins de 2,5 buts',
      m_over35: 'Plus de 3,5 buts', m_under35: 'Moins de 3,5 buts', m_over45: 'Plus de 4,5 buts', m_under45: 'Moins de 4,5 buts',
      m_home_over05: 'Domicile plus de 0,5', m_home_over15: 'Domicile plus de 1,5', m_away_over05: 'Extérieur plus de 0,5', m_away_over15: 'Extérieur plus de 1,5',
      m_home_cs: 'Clean sheet domicile', m_away_cs: 'Clean sheet extérieur',
      g_result: 'Résultat / double chance', g_goals: 'Buts', g_teams: 'Totaux d’équipe / clean sheets', g_btts: 'Les deux équipes / draw no bet',
      errorTitle: 'Le moteur n’a pas pu charger ses données publiées.', errorBody: 'L’instantané public est indisponible ou en cours de construction. Réessayez dans un instant.', retry: 'Réessayer'
    }
  };

  const MARKET_ORDER = ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2', 'dnb_home', 'dnb_away', 'btts', 'btts_no', 'over15', 'under15', 'over25', 'under25', 'over35', 'under35', 'over45', 'under45', 'home_over05', 'home_over15', 'away_over05', 'away_over15', 'home_cs', 'away_cs'];
  const MARKET_GROUPS = [
    { label: 'g_result', keys: ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2'] },
    { label: 'g_goals', keys: ['over15', 'under15', 'over25', 'under25', 'over35', 'under35', 'over45', 'under45'] },
    { label: 'g_btts', keys: ['btts', 'btts_no', 'dnb_home', 'dnb_away'] },
    { label: 'g_teams', keys: ['home_over05', 'home_over15', 'away_over05', 'away_over15', 'home_cs', 'away_cs'] }
  ];
  const LEGACY = { 'HOME WIN': 'home', 'DRAW': 'draw', 'AWAY WIN': 'away', 'OVER 15': 'over15', 'UNDER 15': 'under15', 'OVER 25': 'over25', 'UNDER 25': 'under25', 'OVER 35': 'over35', 'UNDER 35': 'under35', 'BTTS': 'btts', 'BTTS NO': 'btts_no' };

  const t = (key, vars) => {
    let s = (T[lang] && T[lang][key] !== undefined) ? T[lang][key] : (T.en[key] !== undefined ? T.en[key] : key);
    if (vars && typeof s === 'string') Object.keys(vars).forEach(k => { s = s.replaceAll('{' + k + '}', vars[k]); });
    return s;
  };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeUrl = u => /^https?:\/\//i.test(String(u || '')) ? esc(u) : '#';
  function todayEAT() { return new Intl.DateTimeFormat('en-CA', { timeZone: EAT, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()); }
  const locale = () => lang === 'fr' ? 'fr-FR' : 'en-GB';
  const fmtDate = (iso, short) => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'short', day: '2-digit', month: 'short', year: short ? undefined : 'numeric' }).format(new Date(iso + 'T12:00:00+03:00')); } catch { return iso; } };
  const fmtLongDate = iso => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(iso + 'T12:00:00+03:00')); } catch { return iso; } };
  const fmtTime = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '--:--'; } };
  const fmtDateTime = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '—'; } };
  const fmtUpdated = ts => { try { return new Intl.DateTimeFormat(locale(), { timeZone: EAT, day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ts)); } catch { return '—'; } };
  const dayData = date => DATA?.days?.find(d => d.date === date);
  const normMarket = k => LEGACY[String(k || '').toUpperCase()] || k;
  const marketLabel = k => t('m_' + normMarket(k));
  const coverageKey = m => ['full', '12 statistical views', 'Both teams · all markets'].includes(m?.coverage) ? 'full' : 'baseline';
  const topPick = m => {
    if (m?.topPick?.market) return { market: normMarket(m.topPick.market), probability: Number(m.topPick.probability) || 0 };
    const p = m?.picks?.[0];
    if (p?.market) return { market: normMarket(p.market), probability: Number(p.probability) || 0 };
    const mk = m?.markets || {};
    let best = null;
    ['home', 'draw', 'away', 'dc1x', 'dc12', 'dcx2', 'btts', 'btts_no', 'over15', 'under15', 'over25', 'under25', 'over35', 'under35'].forEach(k => {
      if (mk[k] != null && (!best || mk[k] > best.probability)) best = { market: k, probability: mk[k] };
    });
    return best;
  };
  const pct = p => Math.round((Number(p) || 0) * 100);
  const clampW = p => Math.max(0, Math.min(1, Number(p) || 0));
  const bar = (p, cls = '') => `<div class="bar ${cls}" style="--w:${clampW(p)}"><i></i></div>`;
  const asciiBar = p => { const n = Math.round(clampW(p) * 18); return '█'.repeat(n) + '<span>' + '░'.repeat(18 - n) + '</span>'; };
  const safeList = day => (day?.matches || []).filter(m => coverageKey(m) === 'full' && topPick(m) && topPick(m).probability >= 0.70).sort((a, b) => topPick(b).probability - topPick(a).probability);
