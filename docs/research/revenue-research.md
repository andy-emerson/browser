# Revenue research for Mako (research pass, 2026-12-20)

Scope: how a small, new, privacy-first desktop browser with builder tools could fund itself. Truth-seeking: every figure cites a source in the Sources list (S-numbers). **[inferred]** marks my reasoning; **[unverified]** marks something I could not confirm from a primary or reputable secondary source. No figure here is invented; where no public figure exists, the text says so.

## Summary of findings

1. **Search money is the dominant browser revenue, but it scales with users, and Mako has none yet.** Mozilla's 2023 revenue was about $653M, of which search royalties were about $495M (S5); a 2025 report puts Google deal money at about 85% of Mozilla's income (S6). Opera's FY2025 query revenue was $216.8M of $614.8M total, with 284M average MAU in Q4 2025 (S7).
2. **Google can still pay for default search placement in the US, but no longer exclusively, and only on one-year terms.** Judge Mehta's September 2025 ruling barred exclusive deals but allowed payments (S1, S6). The December 5, 2025 final judgment capped default deals at one year (S2, S3). Google appealed on January 16, 2026, and the appeal is pending (S3).
3. **Google syndication (AdSense for Search / WebSearch) for client apps needs Google's written approval in advance.** No public route or threshold exists for a small browser (S8). Google is also closing full-web Programmable Search to new engines. Existing full-web engines must migrate by January 1, 2027, and Google points them to enterprise Vertex AI Search on quote (S9).
4. **Bing's self-serve Search APIs were retired on August 11, 2025.** The replacement, "Grounding with Bing Search", is an Azure AI Agents tool, not a search-results or revenue product (S10). I found no public Bing revenue-share programme for small browsers **[unverified]**.
5. **Brave Search API is a cost, not income.** It costs $5 per 1,000 queries, the free tier ended in early 2026, and the $5 monthly credit needs public attribution (S11). Brave publishes no revenue-share programme for third-party browsers **[unverified, none found]**. Sending users to search.brave.com, which Mako does today, needs no API.
6. **Privacy search engines do pay small browsers.** Vivaldi is paid by DuckDuckGo, Ecosia, Qwant, Startpage, Yahoo and Yandex, and gets nothing from Google (S12). Waterfox is paid by Qwant (S13). Startpage's CMO approached a single-developer Android browser offering to monetize its searches (S14). No public terms or rates were found for any of these.
7. **Mojeek sells an API (£2–£3 per 1,000 requests) and lets the buyer show its own ads with no attribution required** (S15). This is a cost path, not a revenue share.
8. **Brave earns through its own ad network, its own search ads, Premium and VPN, at very large scale.** It had 101M MAU and 42M DAU in September 2025 and nearly 100,000 VPN subscribers (S16). Sacra estimates about $100M of annualised revenue in March 2025 (S17, an analyst estimate).
9. **Kagi's Orion funds itself from users alone: tips, $5/month, or $150 lifetime.** At 1.0 (November 2025) it had 2,480 paid subscribers, more than 1M downloads and six developers (S18). It is the closest analogue to Mako's principles, and it is cross-subsidised by Kagi's paid search **[inferred]**.
10. **Ladybird runs on donations and one-year unrestricted sponsorships through a 501(c)(3), with "no monetization"** (no search deals, tokens or user monetization). Its top tier is $100,000 (FUTO, Shopify, Cloudflare) (S19).
11. **Venture-funded design browsers did not find a revenue model on their own.** The Browser Company raised $128M and sold to Atlassian for $610M in cash (announced September 4, 2025). TechCrunch gives no revenue figures (S20).
12. **Donation-funded hobby browsers draw small sponsor counts.** qutebrowser has 102 current GitHub sponsors (S21), Zen 52 current sponsors (S22), and Floorp is funded by GitHub Sponsors plus corporate sponsors (S23). The amounts are not public.
13. **Grants exist but are narrow.** The Sovereign Tech Fund needs established infrastructure projects used by other open-source projects, with work worth more than €50,000 (S24). Mako, an end-user app with zero users, is a poor fit **[inferred]**. NLnet's mid-2026 calls were limited to two themes (payments, hosting) (S25).
14. **Paid developer tools sell on perpetual-plus-updates licences.** TablePlus charges $99 one-time with one year of updates, and teams pay $99 per seat (S26). Apple's Small Business Program takes 15% from developers under $1M a year (S27). 60% of open-source maintainers are unpaid (S28).
15. **Choice screens help browsers on mobile only.** Apple's EU iOS choice screen needs at least 5,000 EU iPhone downloads in the prior year (S29). Mozilla reports no choice screens on Windows or Mac (S30), so they do nothing for a desktop-only Mako today.

## 1. Search revenue sharing for small browsers

### Regulatory context (dated)

- **US v. Google, remedies (D.D.C., Judge Amit Mehta).**
  - In the September 2025 opinion, Google may not keep exclusive distribution contracts, but it may still pay for preloading and default placement (S1). Google must also share some index and interaction data with qualified competitors, but not advertising data (S1).
  - The final judgment of December 5, 2025 caps default search and AI-app deals at one year (S2, S3).
  - Google filed its notice of appeal on January 16, 2026, and the outcome is pending. ppc.land estimates appellate rulings around late 2027 or 2028 (S3).
  - Effect: the money that funds Mozilla and Opera continues, now on yearly re-bids (S6). The data-sharing remedy may eventually create more search engines that could pay browsers **[inferred]**.
- **EU DMA.** Choice screens for browsers and search engines exist on EU Android and iOS (S30). Apple's iOS eligibility rules: at least 5,000 EU iPhone downloads in the prior year, up to 11 browsers plus Safari, shown in random order (S29). Mozilla reported Firefox DAU up 99% in Germany and 111% on iOS in France after the screens launched (S30, March 2025). There are no desktop choice screens (S30).

### Provider by provider

| Provider | Route for a small browser | Can Mako realistically get it now? | Thresholds / approval | Public rate | Privacy / placement obligations |
|---|---|---|---|---|---|
| **Google** (WebSearch / AdSense for Search client deals) | Client Application Guidelines; Syndication Services need Google's written approval in advance (S8) | Unlikely at zero users **[inferred]** | Not public. Approval only (S8) | None public | Explicit consent for default changes, easy uninstall, content policies (S8). Google ads are profile-based, which conflicts with "keeps nothing" **[inferred]** |
| **Google Programmable Search** | Site search only for new engines (≤50 domains). Full web is enterprise Vertex AI by quote (S9) | No: not a full-web search product for new users | Deadline Jan 1, 2027 for existing full-web engines (S9) | Earlier paid API about $5 per 1,000 (S9) | A cost, not income |
| **Microsoft Bing** | Bing Search APIs retired Aug 11, 2025. Replacement is Grounding with Bing in Azure AI Agents (S10) | No public browser revenue programme found **[unverified]** | n/a | n/a | Bing ads reach browsers indirectly through DuckDuckGo, Ecosia and Yahoo (S31, S32) |
| **Brave Search** | Free to link to. API is paid (S11) | Yes as a default (current state, no money) | API: $5/1k, attribution for the credit (S11) | No revenue share found **[unverified]** | Brave Search is the private, independent default Mako already uses |
| **DuckDuckGo** | Pays Vivaldi (S12). No public programme | Possible but unproven at small scale **[inferred]** | Not public | None public | DDG ads are contextual, not profile-based. Clicks go through Microsoft's network, which DDG says does not tie clicks to a profile (S31) |
| **Ecosia** | Pays Vivaldi (S12). Ecosia is also a Firefox and Brave option (search results) | Possible **[inferred]** | Not public | None public | Results and ads syndicated through System1 (Bing, Startpage, Info.com) (S32) |
| **Startpage** | Pays Vivaldi (S12). Approached Privacy Browser, a single-developer app (S14). Since Aug 2026 a Firefox option in 5 countries (S33) | **Most plausible**: it has approached a tiny browser before (S14) | Not public | None public | Startpage has been majority-owned by System1 since 2019 (S33). Privacy Browser refused, saying a payment would bias its choice of default (S14) |
| **Qwant** | Pays Waterfox (S13) and Vivaldi (S12) | Possible **[inferred]** | Not public | None public | Waterfox lets users change the default at any time (S13) |
| **Yahoo** | Pays Vivaldi (S12) | Unknown | Not public | None public | Search ads served by Bing **[unverified]** |
| **Kagi** | Paid search. Orion is Kagi's own browser (S18) | No revenue-share programme found **[unverified]** | n/a | n/a | Paid, ad-free |
| **Mojeek** | API sale. The buyer may show its own ads (S15) | Cost path only | Pay as you go, card required (S15) | £2–£3 per 1,000 requests (S15) | Zero Data Retention on custom plans (S15) |

**Revenue per user or per 1,000 searches.** None of the providers above publishes a per-search or per-user payout for browsers. The only public per-user figure is Opera's: annualised ARPU of $2.49 in Q4 2025, across all revenue and not only search (S7). Any per-search estimate for Mako would be invented, so none is given.

## 2. How comparable browsers fund themselves

| Browser | Model | Approx. users when revenue worked | Notes |
|---|---|---|---|
| Firefox / Mozilla | Default-search royalties, mostly Google. Also ads, subscriptions, investment income | Hundreds of millions **[unverified count]** | 2023: $653M revenue, $495M of it search royalties (S5). About 85% of income from Google (S6). The Google deal ran to end-2026, and the 2025 ruling kept it legal (S6) |
| Brave | Own ad network (70/30 split with users), Brave Search ads, Premium ($59–$199/yr), VPN, Search API | 101M MAU (Sept 2025) (S16) | About $20M revenue in 2022, about $100M annualised in March 2025 (Sacra estimates, S17) |
| Vivaldi | Search partner deals (not Google), Speed Dial bookmark affiliates, Direct Match, Proton VPN referral share, donations | "Millions" (S12) | Donations are "yet to be a significant portion" of income. Vivaldi says it does no tracking or profiling, only aggregate counts (S12) |
| Opera | Search ("query") revenue plus advertising | 284M avg MAU in Q4 2025 (S7) | FY2025: $614.8M total, $216.8M query, $396.0M ads (S7) |
| Arc / Dia (The Browser Company) | Venture capital. Acquired | n/a | $128M raised; $610M cash acquisition by Atlassian, announced Sept 4, 2025 (S20). No revenue figures given (S20) |
| Orion (Kagi) | User-funded: tips, $5/mo or $50/yr, $150 lifetime. No ads, zero telemetry | 2,480 paid subscribers and over 1M downloads at 1.0 (Nov 2025) (S18) | Six developers. One developer for the first two years (S18). Whether it covers its costs is not public |
| Zen | Donations (GitHub Sponsors and others) | n/a | 52 current sponsors, 126 total. Amounts not shown (S22) |
| Floorp | GitHub Sponsors plus corporate sponsors (CubeSoft, 1Password, SignPath). Sponsors at $100/mo or more may advertise (S23) | n/a | Amounts not public |
| DuckDuckGo browser | Funded by the company: contextual search ads through Microsoft, plus a Privacy Pro subscription (S31) | n/a | The browser is a channel for the search business **[inferred]** |
| Ecosia browser | Search ad profits and shopping affiliate links (S32) | n/a | Launched April 2024. Affiliate revenue goes to green projects (S32) |
| Ladybird | 501(c)(3) donations and one-year unrestricted sponsorships. Explicitly no search deals | Pre-users. First alpha (macOS, Linux) dated 2026-11-23 (S19) | Sponsor tiers run from $1,000 to $100,000. The site lists sponsors but not what each paid (S19) |
| qutebrowser | Crowdfunding in 2016 and 2017, then GitHub Sponsors | n/a | 102 current and 575 total sponsors (S21) |
| Min | GitHub Sponsors page exists | n/a | No sponsor count or amounts are public (S34) |

**Pattern [inferred]:** search revenue becomes meaningful only at millions of users (Vivaldi, Opera, Mozilla, Brave). Below that, every surviving browser in the table is funded by its users (Orion, qutebrowser), by sponsors (Ladybird, Floorp), by a parent business (DuckDuckGo, Ecosia, Kagi), or by venture capital (Arc).

## 3. Other models for Mako's builder side

- **Paid tier or one-time purchase for builder tools.** Comparable tools sell perpetual licences with a fixed update window. TablePlus charges $99 for one device with a year of updates, renews at $59, and sells team seats at $99 each (S26). Orion sells the same pattern to browser users: free core, supporter perks, $150 lifetime (S18). No public revenue figures for these tools were found, so the evidence shows that people sell this way, not that it earns a living at small scale.
- **Paid optional extensions** (full Quarto, Pandoc, a SQL engine). I found no public evidence on paid add-ons to a browser. Quarto and Pandoc are free software **[unverified licence check]**, so payment would be for packaging and integration, not the tool itself **[inferred]**. Licence terms need checking before any of them is bundled in a paid product.
- **Sponsorships and donations.** These keep projects alive at hobby scale: qutebrowser has about 100 current sponsors (S21) and Zen 52 (S22). Ladybird shows that company sponsorship can be large ($100k tiers) for a project with a strong independence story (S19). 60% of maintainers are unpaid (S28, Sept 2024, survey of more than 400).
- **Grants.**
  - Sovereign Tech Fund: invests in established infrastructure used by other open-source projects, with work over €50,000, under an OSI or FSF licence (S24). A poor fit for a new end-user browser **[inferred]**.
  - NLnet / NGI Zero: in mid-2026 it accepted only payments (Taler) and hosting (Fediversity) topics. Its page says the regular call reopens after summer 2026, with a later deadline listed as January 3, 2027 (S25, page internally inconsistent). Grant sizes could not be retrieved **[unverified]**.
  - Both effectively need Mako, or a component of it, to be open source **[inferred]**.
- **Enterprise or organisation licensing.** TablePlus shows the shape: team seats, admin controls to turn off AI or crash reports, MDM deployment and invoicing (S26). Atlassian's purchase of The Browser Company shows a company buyer valuing a work-oriented browser (S20). No evidence was found of a small browser selling organisation licences.
- **App-store distribution.** Apple takes 15% from developers under $1M a year in proceeds (S27). The iOS choice screen needs 5,000 EU downloads a year (S29), and Mako has no iOS app. Mac App Store sandbox rules for a browser with a built-in terminal were not checked **[unverified, likely a conflict]**.

## 4. What each model asks of the design

The test is Mako's principles: Simplicity, Security, Trust (a single trusted/secure switch, secure mode keeps nothing, nothing typed leaves the machine until Return), and the proposed rule that no way of earning may cost users their trust or focus.

| Model | What it asks of Mako | Conflict |
|---|---|---|
| Google default/syndication deal | Google's written approval, consent flows for default changes, and Google's content policies (S8). Payments are tied to default placement, re-bid each year (S2) | **High.** Google ads are profile-based **[inferred]**. Money tied to the default creates the bias Privacy Browser described (S14). Search suggestions may go to the provider **[unverified]**, which would break "nothing typed leaves the machine until Return" |
| Privacy-engine revenue share (Startpage, DDG, Qwant, Ecosia) | A tagged search URL so the partner can count queries **[inferred; terms not public]**, and probably default or preinstall placement (as at Vivaldi and Waterfox, S12, S13) | **Medium.** No profile, but a paid default needs a disclosed rule for choosing the default. Ownership (System1 behind Startpage, S33) and syndication from Bing or Google (S32) should be disclosed. The partner ID in the URL is an identifier, though not a per-user one **[inferred]** |
| Own ads (Brave Ads, Opera) | An ad network, ad slots, and at least aggregate measurement | **High.** Contradicts focus and the ad-blocking secure mode |
| Speed-dial or affiliate bookmarks (Vivaldi) | Preinstalled partner tiles (S12) | **Medium.** Removable, but it is clutter. Vivaldi does this without profiling (S12) |
| VPN referral (Vivaldi with Proton) | A partner integration that earns a share of upgrades (S12) | **Low to medium.** Opt-in. Adds a surface to explain |
| Paid tier / lifetime licence / supporter perks | Licence check (offline-capable), a store or payment page, and gated features | **Low.** Nothing leaves the machine except licence checks. Keep the browser core free and gate only the builder extras (the Orion pattern) **[inferred]**. "Usefulness is the goal" argues against gating safety features |
| Paid extensions | Packaging, licence compliance for bundled tools, updates | **Low.** Fits the optional-parts design **[inferred]** |
| Donations / sponsors | A sponsor page. Possibly sponsor recognition | **Low.** Floorp's "$100/mo may advertise" tier (S23) would conflict. Ladybird's unrestricted, no-roadmap-say terms (S19) would not |
| Grants | Usually an open-source licence and public deliverables (S24) | **Low on trust.** Would require an open-source decision that is not in scope here |
| Enterprise licensing | Admin policy, MDM, invoices (S26) | **Low.** Admin switches that turn features off sit well with "trust" |
| Telemetry for any deal | Partners often want metrics **[unverified]** | **High** if per-user. Aggregate counts are what Vivaldi limits itself to (S12) |

**Gates this research suggests (for the Human, not closed here):**

- Is any search revenue allowed at all? If yes, under what disclosed rule for choosing the default?
- Is Mako open source? This decides whether grants and sponsorship are open to it.
- What is free versus paid in the builder tools?

## Sources

All accessed 2026-12-20 unless noted. Dates are publication dates where known.

- S1. NPR, "In a major antitrust ruling, a judge lets Google keep Chrome but levies other penalties", 2025-09-02. https://www.npr.org/2025/09/02/nx-s1-5478625/google-chrome-doj-antitrust-ruling
- S2. Search Engine Land, "Judge limits Google's default search deals to one year", Dec 2025. https://searchengineland.com/judge-limits-google-default-search-deals-one-year-465863
- S3. PPC Land, "Google files appeal challenging six-year search remedies", 2026 (notice filed 2026-01-16). https://ppc.land/google-files-appeal-challenging-six-year-search-remedies/
- S5. OMG! Ubuntu, Mozilla 2023 financial report, Dec 2024 (figures are for 2023, so dated). https://www.omgubuntu.co.uk/2024/12/mozilla-financial-report-2023-revenue-increase
- S6. OMG! Ubuntu, "Google antitrust ruling: Firefox search deal", 2025-09-02 (updated 2025-09-04). https://www.omgubuntu.co.uk/2025/09/google-antitrust-ruling-firefox-search-deal
- S7. Opera, "Opera reports fourth quarter and full year 2025 results", 2026-02-26. https://opera.gcs-web.com/news-releases/news-release-details/opera-reports-fourth-quarter-and-full-year-2025-results-ahead
- S8. Google AdSense Help, Client Application Guidelines (page dated 2026-11-27). https://support.google.com/adsense/answer/10926790
- S9. heise online, "Google is discontinuing its free web search index for developers", 2025/2026. https://heise.de/-11152411
- S10. Microsoft Learn, "Bing Search API retirement" (retired 2025-08-11). https://learn.microsoft.com/en-us/lifecycle/announcements/bing-search-api-retirement
- S11. Implicator.ai, "Brave drops free Search API tier…", 2026-06-08. https://www.implicator.ai/brave-drops-free-search-api-tier-puts-all-developers-on-metered-billing/
- S12. Vivaldi, "What's Vivaldi's business model?" (2019, modified Feb 2026). https://vivaldi.com/blog/vivaldi-business-model/
- S13. Waterfox, Revenue model policy (undated). https://www.waterfox.com/docs/policies/revenue-model/
- S14. Stoutner, "Privacy Browser will never monetize the default search engine", 2020-07-10 (updated 2022-04-29; old). https://www.stoutner.com/?p=1953
- S15. Mojeek, Web Search API (pricing page). https://www.mojeek.com/services/search/web-search-api/
- S16. Brave, "Brave browser passes 100 million monthly active users", 2025-10-01. https://brave.com/blog/100m-mau/
- S17. Sacra, Brave company profile (analyst estimates). https://sacra.com/c/brave/
- S18. Kagi blog, "Orion 1.0 ✴ Browse Beyond", 2025-11-25. https://blog.kagi.com/orion
- S19. Ladybird homepage (sponsors, FAQ, alpha news 2026-11-23). https://ladybird.org/
- S20. TechCrunch, "Atlassian to buy Arc developer The Browser Company for $610M", 2025-09-04. https://techcrunch.com/2025/09/04/atlassian-to-buy-arc-developer-the-browser-company-for-610m
- S21. ecosyste.ms Sponsors, the-compiler (qutebrowser). https://sponsors.ecosyste.ms/accounts/the-compiler
- S22. ecosyste.ms Sponsors, zen-browser. https://sponsors.ecosyste.ms/accounts/zen-browser
- S23. Floorp README (accessed copy 2026-11-12). https://raw.githubusercontent.com/Floorp-Projects/Floorp/main/README.md
- S24. Sovereign Tech Agency, Sovereign Tech Fund programme page. https://sovereign.tech/programs/fund
- S25. NLnet, call announcement, 2026-06-01 (page shows inconsistent deadlines). https://nlnet.nl/news/2026/20260601-call.html
- S26. TablePlus pricing. https://www.tableplus.com/pricing
- S27. Apple Newsroom, "Apple announces App Store Small Business Program", 2020-11-18 (old, still current per the programme page **[unverified]**). https://www.apple.com/newsroom/2020/11/apple-announces-app-store-small-business-program/
- S28. Tidelift via Business Wire, 2024 State of the Open Source Maintainer Report, 2024-09-17. https://www.businesswire.com/news/home/20240917030299/en/Tidelift-Study-Reveals-Paid-Open-Source-Maintainers-Do-Significantly-More-Critical-Security-and-Maintenance-Work-Than-Unpaid-Maintainers
- S29. Apple Developer, "About the browser choice screen in the EU". https://developer.apple.com/support/browser-choice-screen
- S30. Mozilla blog, "Browser choice? Here's how EU's DMA is helping make it real", 2025-03-06. https://blog.mozilla.org/en/firefox/eu-digital-markets-act/
- S31. DuckDuckGo Help, "How DuckDuckGo makes money". https://duckduckgo.com/duckduckgo-help-pages/company/how-duckduckgo-makes-money
- S32. TechCrunch, "Ecosia launches a cross-platform browser, starts an affiliate link program", 2024-04-22. https://techcrunch.com/2024/04/22/ecosia-launches-a-cross-platform-browser-starts-an-affiliate-link-program/
- S33. PPC Land, "Startpage wins built-in Firefox search slot in 5 European countries", 2026-08-18. https://ppc.land/startpage-wins-built-in-firefox-search-slot-in-5-european-countries/
- S34. GitHub Sponsors, PalmerAL (Min). https://github.com/sponsors/PalmerAL
