"""Reviewed public links only. No article bodies, personal details or search provider output."""
# category, title, direct publisher URL, coverage, matching target (optional)
CATALOG = (
 ("Publisher commercial pages","World Chess sponsorship and advertising","https://support.worldchess.com/en/articles/6899519-sponsorship-and-advertising-with-world-chess","Online tournament sponsorship, not proof of in-app ads","World Chess Events Limited"),
 ("App monetization hubs","BidMachine case studies","https://www.bidmachine.com/blog-categories/case-study","Publisher fill, CPM, bidding and demand",""),
 ("App monetization hubs","Google AdMob resources","https://admob.google.com/home/resources/","Mobile ad formats, yield and retention",""),
 ("App monetization hubs","Unity resources","https://unity.com/resources","Game monetization, user acquisition and LiveOps",""),
 ("App monetization hubs","AppLovin MAX","https://applovin.com/en/monetization","Mediation product, not proof of live usage",""),
 ("App monetization hubs","Digital Turbine case studies","https://www.digitalturbine.com/case-studies","Filter for app developer monetization",""),
 ("App monetization hubs","InMobi case studies","https://advertising.inmobi.com/case-study","Select in-app monetization; distinguish buyer campaigns from publisher results",""),
 ("App monetization hubs","Liftoff case studies","https://www.liftoff.ai/resources/?type=casestudy","Publisher monetization, growth metrics and portfolio scope",""),
 ("App monetization hubs","Appodeal success stories","https://appodeal.com/success-stories/","Games, formats and ad revenue case studies",""),
 ("App monetization hubs","PubMatic case studies","https://pubmatic.com/case-studies/","Publisher and buyer studies; check scope",""),
 ("App monetization hubs","AnyMind newsroom","https://anymindgroup.com/news/","Asia publisher growth and partner announcements",""),
 ("App monetization hubs","Moloco customers","https://www.moloco.com/customers","Separate monetization and acquisition",""),
 ("Acquisition and measurement","Apple Ads success stories","https://ads.apple.com/app-store/success-stories","Acquisition and returning users, not in-app yield",""),
 ("Acquisition and measurement","BIGO Ads cases","https://bigoads.com/resources/case","Check whether the case is acquisition or monetization",""),
 ("Acquisition and measurement","AppsFlyer customers","https://www.appsflyer.com/customers/","Attribution and marketing outcomes",""),
 ("Acquisition and measurement","Adjust case studies","https://www.adjust.com/resources/case-studies/","Attribution and user acquisition",""),
 ("Acquisition and measurement","Singular case studies","https://www.singular.net/case-studies/","Acquisition efficiency and measurement",""),
 ("Funding and launches","Makers Fund news","https://www.makersfund.com/news","Game funding and original portfolio updates",""),
 ("Funding and launches","Lumikai","https://www.lumikai.com/","India interactive-media and gaming investments",""),
 ("Funding and launches","Supercell developer grants","https://supercell.com/en/news/developer-grants-program/","Non-dilutive support; not an equity round",""),
 ("Funding and launches","Play Ventures news","https://www.play.vc/news","Official investor and portfolio announcements",""),
 ("Funding and launches","BITKRAFT press","https://www.bitkraft.vc/press/","Official funding and portfolio announcements",""),
 ("Funding and launches","a16z Speedrun","https://a16z.com/speedrun/","Games and entertainment accelerator",""),
 ("Funding and launches","Supercell Investments news","https://investments.supercell.com/news/","First-party game studio investment announcements",""),
 ("Funding and launches","BITKRAFT: Why we invested in Circle Games","https://www.bitkraft.vc/insights/why-we-invested-in-circle-games-2","Investor commentary, not monetization proof","Circle Games"),
 ("Funding and launches","BITKRAFT: Why we invested in Appcharge","https://www.bitkraft.vc/insights/why-we-invested-in-appcharge/","Funding and direct-to-consumer commerce","Appcharge"),
 ("Technical and platform evidence","Google AdMob Android custom events","https://developers.google.com/admob/android/custom-events/setup","Waterfall custom adapter documentation",""),
 ("Technical and platform evidence","IAB Tech Lab ads.txt and app-ads.txt","https://iabtechlab.com/ads-txt/","Authorized sellers, not live spend or mediation",""),
 ("Technical and platform evidence","IAB Tech Lab sellers.json","https://iabtechlab.com/sellers-json/","Declared seller identities, not live traffic",""),
 ("Technical and platform evidence","Android vitals","https://developer.android.com/google/play/vitals","Real crash and ANR metrics require authorized Play Console data",""),
 ("Technical and platform evidence","Apple Developer News","https://developer.apple.com/news/","Platform releases and App Store changes",""),
 ("Technical and platform evidence","AppGoblin data exports and methodology","https://appgoblin.info/docs/data-exports","Understand modeled estimates and SDK evidence",""),
 ("LinkedIn · public links only","AppGoblin: Public SDK scanning post","https://www.linkedin.com/posts/appgoblin_did-you-know-scan-any-ios-or-android-app-activity-7470415393661247488-fOih","Vendor methodology announcement; no automated LinkedIn reading",""),
 ("LinkedIn · public links only","AppGoblin: March UA report announcement","https://www.linkedin.com/posts/appgoblin_appgoblin-march-2026-ua-report-brand-new-activity-7447720417374625792-OHB-","Acquisition announcement, not publisher yield",""),
 ("Publisher case studies","CallApp × BidMachine","https://www.bidmachine.com/blog/callapp-increases-global-fill-rates-with-bidmachine","Historical fill and auction yield","CallApp"),
 ("Publisher case studies","Fugo × BIGO Ads","https://bigoads.com/resources/case/37","Historical market and format signals across Fugo titles","Fugo"),
 ("Publisher case studies","Happy Color × Apple Ads","https://ads.apple.com/app-store/success-stories/happy-color","Re-acquisition, not ad yield","Happy Color"),
 ("Publisher case studies","Brain Test × Unity LevelPlay","https://unity.com/resources/unico-studio-brain-test","Bidding and waterfall comparison","Brain Test"),
 ("Publisher case studies","Galaxy Attack × Unity","https://unity.com/resources/rocket-studio-galaxy-attack","Historical fill and ad ARPDAU","Galaxy Attack"),
 ("Publisher case studies","Cats & Soup × Unity","https://unity.com/resources/neowiz-cats-soupplay","Hybrid monetization and historical eCPM","Cats & Soup"),
 ("Publisher case studies","Truecaller × Moloco","https://www.moloco.com/case-studies/truecaller-scales-native-video-monetization-with-the-moloco-sdk","Native video and regional demand; not evidence about other caller-ID apps","Truecaller"),
 ("Publisher case studies","Locket Widget × Moloco","https://www.moloco.com/case-studies/locket-widget","Historical placement and Nimbus integration","Locket"),
 ("Publisher case studies","comico × Moloco","https://www.moloco.com/case-studies/comico-sdk","Historical MAX bidding comparison","comico"),
 ("Publisher case studies","Polaris Office × Moloco","https://www.moloco.com/case-studies/polaris-office-sdk","Subscriptions and ad yield","Polaris Office"),
 ("Publisher case studies","Alarmy × Verve","https://verve.com/case-studies/delightroom-alarmy/","Historical placement and monetization testing","Alarmy"),
 ("Publisher case studies","Oakever Games × Verve","https://verve.com/case-studies/oakever-games/","Casual games and regional monetization","Oakever Games"),
 ("Publisher case studies","S3Tech × AnyMind","https://anymindgroup.com/news/press-release/s3tech-anymanager/","Vietnam utility apps and historic AdMob diversification","S3Tech"),
 ("Publisher case studies","ABI × AnyMind","https://anymindgroup.com/news/press-release/abi-anymind-optimization","Vietnam game portfolio case, not a current stack signal","OneSoft"),
 ("Publisher case studies","9GAG × PubMatic","https://pubmatic.com/case-studies/how-a-popular-social-media-platform-is-improving-in-app-monetization-with-pubmatics-openwrap-sdk/","Historical in-app bidder management","9GAG"),
 ("Publisher case studies","Business Empire × Appodeal","https://appodeal.com/success-stories/making-15k-a-day-as-a-sole-indie-developer/","Historical banner, interstitial and rewarded use","Business Empire"),
)
CATEGORIES=tuple(dict.fromkeys(row[0] for row in CATALOG))

def catalog_search(query="", category="All topics"):
    tokens=query.casefold().split()
    return [r for r in CATALOG if (category=="All topics" or r[0]==category)
            and all(t in " ".join(r).casefold() for t in tokens)]

def catalog_matches(app,publisher):
    import re
    normalized=lambda x: " ".join(re.findall(r"[\w]+",x.casefold()))
    match=" "+normalized(app+" "+publisher)+" "
    return [r for r in CATALOG if r[4] and " "+normalized(r[4])+" " in match]
