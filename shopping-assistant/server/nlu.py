"""Language understanding for the MyStore assistant (ported from Project_ULTRA's nlu.py / store.normalise).

normalise (slang, Roman Urdu, number words, typo correction against the REAL catalogue vocabulary)
-> split multi-request messages -> weighted intent scoring -> slots (quantity, price range, sort, category, page)
-> reference resolution ("the second one", "it", "the cheaper one", "the watch") against what was last shown or the cart.
"""
import re

from catalog import tokens

SLANG = [(r"\bwanna\b", "want to"), (r"\bgimme\b", "give me"), (r"\blemme\b", "let me"), (r"\bthx\b|\bty\b", "thanks"), (r"\bpls\b|\bplz\b", "please"),
         (r"\bu\b", "you"), (r"\bur\b", "your"), (r"\bim\b", "i'm"), (r"\bcant\b", "can't"), (r"\bdont\b", "don't"), (r"\bwhats\b", "what's"),
         (r"\b(?:a )?couple of\b", "2"), (r"\bhalf a dozen\b", "6"), (r"\bt[\s-]?shirts?\b", "t-shirt"), (r"\btee[\s-]?shirts?\b", "t-shirt"),
         (r"\bwish ?list\b", "wishlist"), (r"\bcheck out\b", "checkout"), (r"\bsun\s+glasses\b", "sunglasses"), (r"\bear\s?buds\b", "earbuds"),
         (r"\bwater bottle\b", "bottle"), (r"\bhand\s?bags?\b", "handbag"), (r"\bback\s?packs?\b", "backpack")]
# Roman Urdu -> English, so mixed-language customers are understood (subset of Project_ULTRA's map that applies to this store)
ROMAN = {"chahiye": "want", "chahiyen": "want", "chahye": "want", "chahiya": "want", "dikhao": "show", "dikhaye": "show", "dikhaiye": "show", "dikhayen": "show",
         "dikhana": "show", "mujhe": "", "muje": "", "liye": "for", "sasta": "cheap", "sasti": "cheap", "saste": "cheap", "mehnga": "expensive", "mehngi": "expensive",
         "mehngay": "expensive", "iska": "this", "isko": "this", "yeh": "this", "ye": "this", "wo": "that", "woh": "that", "wala": "", "wali": "", "wale": "",
         "rang": "color", "badlo": "change", "karo": "", "kijiye": "", "kar": "", "dein": "", "den": "", "kitna": "how much", "kitne": "how much", "kitni": "how much",
         "ka": "", "ki": "", "ko": "", "hai": "", "hain": "", "aur": "and", "bhi": "also", "kuch": "something", "bohat": "very", "bahut": "very", "zyada": "more", "acha": "good",
         "achha": "good", "achi": "good", "theek": "ok", "thik": "ok", "nahi": "no", "nahin": "no", "haan": "yes", "han": "yes", "jee": "yes", "ji": "yes", "kya": "what",
         "kaun": "which", "kaunsa": "which", "kaunsi": "which", "hatao": "remove", "nikalo": "remove", "daalo": "add", "dalo": "add", "khareedna": "buy", "kharidna": "buy",
         "madad": "help", "shukriya": "thanks", "qeemat": "price", "kimat": "price", "paisay": "price", "bhejo": "send", "khatam": "clear",
         "khaali": "empty", "khali": "empty", "pehle": "first", "pehla": "first", "doosra": "second", "dusra": "second", "teesra": "third", "tesra": "third",
         "kam": "less", "upar": "above", "se": "than", "mard": "men", "aurat": "women", "ghari": "watch", "ghadi": "watch", "chashma": "sunglasses",
         "joota": "shoes", "jootay": "shoes", "joote": "shoes"}
# Urdu script (what the browser's Urdu speech recognition returns) -> English words the rest of the NLU already understands
URDU = {"دکھاؤ": "show", "دکھائیں": "show", "دکھاو": "show", "دکھا": "show", "چاہیے": "want", "چاہئے": "want", "مجھے": "", "کے": "", "کا": "", "کی": "", "کو": "", "ہے": "", "ہیں": "", "لیے": "for", "لئے": "for",
        "سستا": "cheap", "سستی": "cheap", "سستے": "cheap", "مہنگا": "expensive", "مہنگی": "expensive", "جوتا": "shoes", "جوتے": "shoes", "گھڑی": "watch", "چشمہ": "sunglasses", "عینک": "sunglasses",
        "شرٹ": "shirt", "ٹی": "t", "ہوڈی": "hoodie", "جیکٹ": "jacket", "بیگ": "bag", "بیگز": "bag", "کارٹ": "cart", "ٹوکری": "cart", "چیک": "check", "آؤٹ": "out", "قیمت": "price", "کتنا": "how much", "کتنی": "how much",
        "ڈالو": "add", "ڈال": "add", "شامل": "add", "ہٹاؤ": "remove", "نکالو": "remove", "خالی": "empty", "موازنہ": "compare", "آرڈر": "order", "رابطہ": "contact", "نمبر": "number", "ڈیلیوری": "delivery",
        "مردانہ": "men", "زنانہ": "women", "عورتوں": "women", "مردوں": "men", "اور": "and", "سے": "than", "کم": "less", "ہاں": "yes", "نہیں": "no", "شکریہ": "thanks", "مدد": "help", "پسندیدہ": "wishlist",
        "ٹرائی": "try", "آن": "on", "پہن": "try on", "کر": "", "کرو": "", "کریں": "", "دیں": "", "دو": "", "ہزار": "thousand", "سو": "hundred"}
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
ORD = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "last": -1}
COMMAND_WORDS = {"checkout", "cart", "basket", "wishlist", "remove", "cheaper", "cheapest", "compare", "details", "recommend", "similar", "quantity", "contact",
                 "delivery", "payment", "return", "refund", "electronics", "fashion", "accessories", "favourite", "favorite", "expensive", "discount"}
# real words one typo away from a catalogue word: never "correct" these (from Project_ULTRA)
COMMON = set("""about after again always another around because before being below could every first other please right shall should since still their there these thing
think those three today under until which while would check order orders price prices thanks hello party parts part wear want like need show then this that them with
watch match latch catch batch water later shoes shows shops shots short smart start store story stock bottles bottle cheap cheat chat what where when items""".split())


def _within1(a, b):
    if a == b: return True
    if abs(len(a) - len(b)) > 1: return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
    if len(a) == len(b): return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    return a[i + 1:] == b[i:] if len(a) > len(b) else a[i:] == b[i + 1:]


def normalise(text, cat=None):
    """Slang, Roman Urdu, then one-typo correction against the catalogue's own words ("earbuds", "sunglases" -> "sunglasses")."""
    t = " " + str(text).lower().strip() + " "
    if re.search(r"[\u0600-\u06FF]", t):                                   # Urdu script: map word by word, drop punctuation
        t = " " + " ".join(URDU.get(w, w) for w in re.sub(r"[\u060C\u061F\u06D4.,!?]", " ", t).split()) + " "
    t = re.sub(r"\b(?:ke|kay|k) liye\b", " for ", t)
    t = re.sub(r"\b[a-z]+\b", lambda m: ROMAN.get(m[0], m[0]), t)
    for pat, rep in SLANG: t = re.sub(pat, rep, t)
    if cat is not None:
        targets = sorted({w for w in (cat.vocab | COMMAND_WORDS) if len(w) >= 5 and "-" not in w})

        def fix(m):
            w = m.group(0)
            if w in COMMON or w in COMMAND_WORDS or cat.known(tokens(w)[0] if tokens(w) else w): return w
            for base, tail in ((w, ""), (w[:-1], "s") if w.endswith("s") else (None, "")):
                if base and len(base) >= 5:
                    c = [v for v in targets if v[0] == base[0] and _within1(base, v)]
                    if len(c) == 1: return c[0] + tail          # ambiguous corrections are left alone
            return w
        t = re.sub(r"\b[a-z]{5,}\b", fix, t)
    return re.sub(r"\s+", " ", t).strip()


# --------------------------------------------------------------------------------------------- slots
_NUM = r"(\d[\d,]*(?:\.\d+)?)\s*(k\b)?"
_CUR = r"(?:rs\.?|pkr|rupees?)?\s*"


def _amount(num, k):
    v = float(num.replace(",", ""))
    return v * 1000 if k else v


def price_range(t):
    """'under 3000', 'between 1k and 4,000', 'rs 2000 se kam', 'above 2500', 'around 3000' -> (min, max)."""
    m = re.search(rf"between\s*{_CUR}{_NUM}\s*(?:and|to|-)\s*{_CUR}{_NUM}", t) or re.search(rf"{_CUR}{_NUM}\s*(?:-|to)\s*{_CUR}{_NUM}(?=\s*(?:rs|pkr|rupees?|$|\b))", t)
    if m and re.search(r"\b(?:between|price|rs|pkr|rupees?|range|from)\b|\d\s*-\s*\d", t):
        a, b = _amount(m[1], m[2]), _amount(m[3], m[4])
        return min(a, b), max(a, b)
    lo = hi = 0.0
    m = re.search(rf"(?:under|below|less than|cheaper than|within|max(?:imum)?|up ?to|not more than|budget(?: is| of)?|no more than)\s*{_CUR}{_NUM}", t) or re.search(rf"{_CUR}{_NUM}\s*(?:rs|pkr|rupees?)?\s*(?:than less|or less|max|tak)\b", t)
    if m: hi = _amount(m[1], m[2])
    m = re.search(rf"(?:over|above|more than|at least|min(?:imum)?|starting (?:at|from)|from)\s*{_CUR}{_NUM}", t) or re.search(rf"{_CUR}{_NUM}\s*(?:rs|pkr|rupees?)?\s*(?:than (?:more|above)|or more|plus)\b", t)
    if m: lo = _amount(m[1], m[2])
    if not lo and not hi:
        m = re.search(rf"(?:around|about|roughly|approximately|near)\s*{_CUR}{_NUM}", t)
        if m: v = _amount(m[1], m[2]); lo, hi = round(v * 0.8), round(v * 1.2)
    if not lo and not hi:
        m = re.search(rf"(?:i have|i've got|i can (?:spend|afford)|my budget|budget)\s*(?:is|of)?\s*{_CUR}{_NUM}", t)
        if m: hi = _amount(m[1], m[2])
    return lo, hi


def strip_prices(t):
    t = re.sub(rf"between\s*{_CUR}{_NUM}\s*(?:and|to|-)\s*{_CUR}{_NUM}", " ", t)
    t = re.sub(rf"(?:rs\.?|pkr)\s*{_NUM}|{_NUM}\s*(?:rs|pkr|rupees?)\b|\b\d[\d,]*\s*k\b|\b\d{{3,}}[\d,]*\b", " ", t)
    return t


def sort_of(t):
    if re.search(r"\b(?:cheapest|lowest price|low to high|cheap(?:est)? first|price ascending|ascending|least expensive) ?(?:first|on top)?\b|\bsort\b.*\b(?:low|cheap)", t) and not re.search(r"\bhigh to low\b", t): return "asc"
    if re.search(r"\b(?:most expensive|priciest|highest price|high to low|expensive first|price descending|descending)\b|\bsort\b.*\b(?:high|expensive)", t): return "desc"
    if re.search(r"\b(?:featured|default order|original order)\b", t): return "featured"
    return ""


def qty_of(t):
    """Quantity without stealing ordinals, prices or years (from Project_ULTRA, with rupee prices)."""
    s = strip_prices(t.lower())
    s = re.sub(r"\b(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th)\s+ones?\b|\b(?:under|below|above|over)\s+\d+", " ", s)
    words = "|".join(NUMW)
    for pat in (rf"\b(?:quantity|qty|amount)\s*(?:of|is|=|to)?\s*(\d{{1,2}}|{words})\b", rf"\bx\s*(\d{{1,2}}|{words})\b", rf"\b(\d{{1,2}}|{words})\s*(?:x|pcs?|pieces?|items?|units?|of (?:them|those|these|it))\b",
                rf"\b(?:add|get|take|buy|grab|want|need|make it|make that|set it to|to)\s+(\d{{1,2}}|{words})\b"):
        m = re.search(pat, s)
        if m:
            v = int(m[1]) if m[1].isdigit() else NUMW[m[1]]
            return v
    m = re.search(r"\b(\d{1,2})\b", s)
    if m: return int(m[1])
    m = re.search(rf"\b({words})\b(?!\s+(?:more|less))", s)
    return NUMW[m[1]] if m and m[1] != "one" else (1 if m else None)


PAGES = {"about": "about", "contact": "contact", "home": "shop", "shop": "shop", "store": "shop", "main": "shop", "products": "shop"}


def page_of(t):
    m = re.search(r"\b(about|contact|home|shop|store|main|products)\b", t)
    return PAGES.get(m[1], "") if m else ""


# --------------------------------------------------------------------------------------------- intents
_N = r"(?:\d{1,2}|" + "|".join(NUMW) + r")"
INTENTS = {
    "wishlist_remove": [(r"\b(?:remove|delete|take|drop|unsave|clear)\b.*\b(?:wishlist|favou?rites?|saved)\b|\bunsave\b", 7)],
    "view_wishlist": [(r"\b(?:show|open|view|see|check|display|list)\b.*\b(?:wishlist|favou?rites|saved(?: items?)?)\b|\bwhat(?:'s| is)? (?:in|on) (?:my |the )?(?:wishlist|favou?rites|saved items)\b|^(?:my |the )?(?:wishlist|saved items?|favou?rites)\??$|\bwhat (?:have i|did i) save", 6.5)],
    "wishlist_add": [(r"\b(?:wishlist|favou?rites?|bookmark|save (?:it|this|that|them|the|for later)|saved?\b)", 3), (r"\b(?:add|put|save|keep)\b.*\b(?:wishlist|favou?rites?|saved)\b|\bsave (?:it|this|that) for later\b", 3)],
    "clear_cart": [(r"\b(?:empty|clear|reset|wipe)\s+(?:out\s+)?(?:my\s+|the\s+)?(?:cart|basket)\b|\bremove (?:everything|all(?: (?:the )?items)?)(?: from (?:my |the )?(?:cart|basket))?\b|\bdelete (?:my |the )?(?:cart|basket)\b|\bcart (?:empty|clear)\b|\bstart (?:my )?cart over\b", 6)],
    "set_qty": [(rf"\bmake (?:it|that|them) {_N}\b|\b(?:change|update|set|edit|adjust)\s+(?:the\s+)?(?:quantity|qty|amount)\b|\b(?:quantity|qty) (?:to|of|is)\b|\b{_N} (?:instead|only)\b|\bjust {_N}\b(?! ?(?:rs|k\b))|\b(?:increase|reduce|raise|lower|bump)\b.*\bto {_N}\b|\bi (?:only )?(?:want|need|meant) {_N} (?:instead|only|not)\b", 4.5)],
    "remove": [(r"\b(?:remove|delete|take out|take off|drop|get rid of)\b", 3.5)],
    "close_cart": [(r"\b(?:close|hide|dismiss)\s+(?:the\s+|my\s+)?(?:cart|basket)\b", 6)],
    "view_cart": [(r"\b(?:my cart|my basket|show (?:me )?(?:my |the )?(?:cart|basket)|open (?:my |the )?(?:cart|basket)|what(?:'s| is) in (?:my |the )?(?:cart|basket)|cart total|view (?:my |the )?cart|see (?:my |the )?cart|go to (?:my |the )?cart)\b|^(?:cart|basket)\??$|\bhow much (?:is|do i owe|in) (?:my )?(?:cart|total)\b", 4.5)],
    "checkout": [(r"\bcheckout\b|\bplace (?:my |the |an |this )?order\b|\b(?:confirm|complete|finali[sz]e|submit|send) (?:my |the )?(?:order|purchase)\b|\bbuy (?:everything|it all|all of (?:it|them))\b|\border (?:now|it|on whatsapp|kar)\b|\bpay now\b|\bproceed to (?:pay|checkout)\b|\bi(?:'m| am) (?:done|ready to (?:order|buy|pay))\b", 4.2)],
    "try_on": [(r"\btry(?:[- ]?on| it on| this on| that on| them on)\b|\bvirtual(?:ly)? try\b|\bhow (?:would|will|does|do) (?:it|this|that|i) look(?: on me| in it)?\b|\btry (?:the|this|that|it)\b", 5)],
    "compare": [(r"\bcompare\b|\bcomparison\b|\bdifference between\b|\bversus\b|\bvs\.?\b|\bwhich (?:one )?(?:is|are) better\b|\bwhich (?:one )?should i (?:get|buy|pick|choose|take)\b|\bhelp me (?:choose|decide|pick)\b", 4.5)],
    "info_rank": [(r"\bwhich (?:one )?(?:is|are) (?:the )?(?:cheapest|cheaper|most expensive|priciest|more expensive|best value|biggest discount)\b|\b(?:cheapest|most expensive|priciest) (?:one|option|product|item)\b", 4)],
    "details": [(r"\btell me (?:more )?about\b|\bdetails?\b|\bmore info\b|\binformation (?:on|about)\b|\bdescribe\b|\bspecs?\b|\bfeatures?\b|\bwhat is (?:the|this|that|it)\b|\bis (?:it|this|that|the [\w ]{3,25}?) on sale\b|\bhow much\b|\bprice of\b|\bwhat(?:'s| is) the price\b|\bcost of\b|\bwhat does (?:it|this|that) cost\b|\b(?:show|view|open) (?:me )?(?:the )?(?:product|item)\b", 3.5)],
    "refine": [(r"\bcheaper\b|\bless expensive\b|\blower price\b|\bpricier\b|\bmore expensive (?:ones?|options?)\b|\bsomething (?:cheaper|pricier)\b|\bshow (?:me )?more\b", 3.4)],
    "similar": [(r"\bsimilar\b|\balternatives?\b|\b(?:more |something )?like (?:this|that|it)\b|\banything else like\b", 3.5)],
    "recommend": [(r"\brecommend\w*\b|\bsuggest\w*\b|\bbest ?sell\w*\b|\bpopular\b|\btop (?:picks?|products?|items?)\b|\bwhat should i (?:buy|get)\b|\bgift\b|\bpresent\b|\bdeals?\b|\boffers?\b|\bon sale\b|\bsale items?\b|\bdiscount(?:ed|s)?\b|\bbargains?\b|\bbest\b", 3)],
    "sort": [(r"\bsort\b|\border (?:them |it )?by\b|\b(?:low|high) to (?:high|low)\b|\b(?:cheapest|lowest price|most expensive|highest price|priciest) first\b|\barrange\b", 4.2)],
    "clear_filters": [(r"\b(?:clear|reset|remove|undo)\b.*\bfilters?\b|\bshow (?:me )?(?:all|everything)(?: (?:the )?(?:products|items))?\b|^all products$|\bno filters?\b|\bfull catalog(?:ue)?\b", 5.5)],
    "add_to_cart": [(r"\b(?:add|put|buy|grab|take|order|purchase)\b", 2.2), (r"\bto (?:my |the )?(?:cart|basket)\b", 2.5), (r"\bi(?:'ll| will) (?:take|have|get|buy)\b|\badd (?:one|another) more\b|\bone more\b", 2.5)],
    "navigate": [(r"\b(?:go|take me|open|navigate|bring me|switch|move|visit)\s+(?:back\s+)?(?:to\s+)?(?:the\s+)?(?:about|contact|home|shop|store|main|products)(?:\s+(?:us|page))?\b|\babout (?:us|page)\b|\bcontact (?:us )?page\b|\bhome ?page\b|\bback to (?:the )?(?:shop|store|home)\b", 4.6)],
    "contact_info": [(r"\bcontact\b|\bphone number\b|\byour (?:number|phone|email|address)\b|\bcall (?:you|the store)\b|\be-?mail\b|\bwhatsapp (?:number|support)\b|\bwhere are you (?:located|based)\b|\b(?:store|shop) (?:address|location)\b|\breach you\b|\bcustomer (?:care|support|service)\b|\btalk to (?:a |an )?(?:human|person|someone|agent)\b", 3.6)],
    "payment_info": [(r"\bpayment\b|\bpay(?:ing)? (?:method|option)s?\b|\bcash on delivery\b|\bcod\b|\b(?:credit|debit) card\b|\bcard payment\b|\bjazz ?cash\b|\beasy ?paisa\b|\bbank transfer\b|\bhow (?:can|do|will|should) i pay\b|\bonline payment\b|\bpay (?:by|with|online)\b", 4.4)],
    "order_status": [(r"\b(?:where|status|track\w*)\b.*\b(?:order|parcel|package)\b|\border (?:status|number|history)\b|\bmy orders?\b|\b(?:cancel|change) (?:my |the )?order\b", 4.6)],
    "delivery_info": [(r"\bdeliver(?:y|ies|ed)?\b|\bshipping\b|\bship (?:to|it)\b|\bdispatch\b|\bhow long (?:does|will|until)\b", 3.4)],
    "returns_info": [(r"\breturns?\b|\brefunds?\b|\bexchange\b|\bwarranty\b|\bguarantee\b", 3.6)],
    "account": [(r"\blog ?in\b|\blog ?out\b|\bsign ?(?:in|up|out)\b|\bregister\b|\b(?:my |an |create (?:an )?)account\b|\bpassword\b|\bmy profile\b", 4)],
    "help": [(r"\bwhat (?:can|do) you (?:do|know|offer)\b|\bhow (?:do|does) (?:this|it|that|you) work\b|\bwhat are you (?:able|good)\b|\bcapabilit\w+\b|\bwhat (?:else )?can i (?:ask|say)\b|^\s*(?:help|help me|\?)\s*\??\s*$|\bshow me what you can do\b|\bmadad\b", 4)],
    "identity": [(r"\bwho are you\b|\bwhat(?:'s| is) your name\b|\bare you (?:a |an )?(?:bot|robot|ai|human|real|person|machine|chatbot)\b|\bwho (?:made|built|created) you\b|\bintroduce yourself\b|\bwhat are you\b(?! (?:able|good|doing))", 4.5)],
    "bye": [(r"^\s*(?:bye|goodbye|good ?night|see you|see ya|cya|take care|that'?s all|that is all|i'?m done|nothing else|no thanks that'?s all)\b|\bkhuda hafiz\b|\ballah hafiz\b", 3.5)],
    "smalltalk": [(r"\bhow are you\b|\bhow'?s it going\b|\bwhat'?s up\b|\bhow'?s your day\b|\bare you (?:there|ok|okay|awake)\b", 4)],
    "thanks": [(r"\bthanks?\b|\bthank you\b|\bcheers\b|\bgreat job\b|\bawesome\b|\bperfect\b|\bnice one\b", 3)],
    "greet": [(r"^\s*(?:hi+|hello|hey|salaam|salam|assalam\w*|aoa|good (?:morning|evening|afternoon))\b", 3)],
    "cancel": [(r"^\s*(?:no|nope|cancel|never ?mind|stop|forget it|don'?t)\b[\s.!]*$", 3)],
    "yes": [(r"^\s*(?:yes|yeah|yep|sure|ok(?:ay)?|confirm|go ahead|do it|please do|yes please)\b[\s.!]*$", 3)],
    "search": [(r"\b(?:show|find|looking for|look for|search|i need|i want|need|want|any|do you have|do you sell|got any|have you got|browse|list)\b", 1.5)],
}
PRI = ["wishlist_remove", "view_wishlist", "clear_cart", "close_cart", "set_qty", "checkout", "try_on", "order_status", "payment_info", "returns_info", "account",
       "remove", "wishlist_add", "view_cart", "compare", "info_rank", "sort", "clear_filters", "navigate", "details", "similar", "add_to_cart", "recommend", "refine",
       "contact_info", "delivery_info", "identity", "help", "bye", "smalltalk", "search", "cancel", "yes", "thanks", "greet"]
TRANSACTIONAL = {"add_to_cart", "set_qty", "remove", "clear_cart", "checkout", "wishlist_add", "wishlist_remove", "try_on"}


def tone(t):
    if re.search(r"\b(angry|terrible|useless|stupid|hate|annoying|worst|ridiculous|not working|frustrat\w*|rubbish|awful)\b", t): return "frustrated"
    if re.search(r"\b(confus\w*|i don't (?:understand|get)|makes? no sense|huh)\b", t): return "confused"
    return "neutral"


def split(text):
    """'add the watch and show me bags' -> two requests (from Project_ULTRA)."""
    parts = re.split(r"\s*(?:;|\band then\b|\bthen\b|\band also\b|\bafter that\b)\s*|\s+(?:and|also|aur)\s+(?=(?:add|show|find|remove|delete|checkout|check out|get|put|buy|search|tell|open|go|take me|sort|save|compare|try|clear|empty|what|where|how|i want|i need)\b)", text)
    return [p.strip(" ,.") for p in parts if p and p.strip(" ,.")] or [text]


def understand(text, cat):
    t = normalise(text, cat)
    sc = {}
    for name, pats in INTENTS.items():
        v = sum(w for p, w in pats if re.search(p, t))
        if v: sc[name] = v
    category = cat.category_of(strip_prices(t))
    lo, hi = price_range(t)
    srt = sort_of(t)
    words = [w for w in cat.query_tokens(strip_prices(t)) if cat.known(w) and not (category and set(tokens(category)) & ({w} | cat.canon.get(w, set())))]
    unknown = [w for w in cat.query_tokens(strip_prices(t)) if not cat.known(w) and w not in _FILLER and not w.isdigit()]
    structured = bool(category or lo or hi or words)
    if structured: sc["search"] = sc.get("search", 0) + 2
    if (lo or hi) and "recommend" not in sc: sc["search"] = sc.get("search", 0) + 1
    if srt and "sort" not in sc and not structured: sc["sort"] = 3
    top = max(sc, key=lambda k: (sc[k], -PRI.index(k))) if sc else "unknown"
    rest = sorted((v for k, v in sc.items() if k != top), reverse=True)
    conf = round(sc.get(top, 0) / (sc.get(top, 0) + (rest[0] if rest else 0) + 0.5), 2)
    return {"text": text, "clean": t, "intent": top, "confidence": conf, "scores": sc, "tone": tone(t), "category": category, "min": lo, "max": hi,
            "sort": srt, "words": words, "unknown": unknown, "qty": qty_of(t), "page": page_of(t)}


# words that carry intent, not product meaning: never reported as "I couldn't find X"
_FILLER = set("""add put take grab order purchase cart basket remove delete drop wishlist favourite favorite saved save checkout price prices cost how much cheap cheaper cheapest
expensive costly sort sorted arrange low high lowest highest under below above over between less more than around about budget rs pkr rupee one two three four five six seven
eight nine ten it this that these those them both other another first second third fourth fifth last please thank thanks hi hello hey yes no ok okay compare comparison versus
vs better best which what whats where when who why how can could would should will tell detail details info information describe spec feature similar like alternative recommend
suggest suggestion popular top gift present deal deals offer offers sale discount discounted bargain try on virtual look looks quantity qty instead just only make set change update
increase reduce clear reset filter filters everything open close view see go back page show find search need want looking also and or but not don't new good nice great cool
from to of in on at by is are was were be am i me my mine you your we us our they he she him her his its for with without into out up down off here there now then today
send place confirm proceed done ready buy pay paying payment delivery deliver shipping contact phone email address whatsapp return refund exchange account login
dad father mom mum mother wife husband brother sister son daughter friend friends boyfriend girlfriend kid kids family someone birthday anniversary""".split())


def _by_words(words, pool, cat, pool_kind):
    scored = [(cat.score(p, words), p) for p in cat.products]
    best = max((sc for sc, _ in scored), default=0)
    if not best: return [], False
    hit = [p for sc, p in scored if sc == best]
    inpool = [p for p in hit if p in pool]
    if inpool and (pool_kind == "cart" or len(hit) > 1): hit = inpool
    return hit, len(hit) > 1


def _words(t, cat):
    """Known product words in the text; gender words ("her", "men") only count when nothing else names a product."""
    words = [w for w in cat.query_tokens(strip_prices(t)) if cat.known(w)]
    gender = [w for w in words if ({w} | cat.canon.get(w, set())) & {"men", "women"}]
    return ([w for w in words if w not in gender], False) if len(gender) < len(words) else (words, bool(gender))


def resolve_refs(t, shown, focus, cat, pool_kind="shown", multi=False):
    """Which product(s) does the customer mean? Returns (products, ambiguous).
    `shown` is the pool the words refer to first: products last listed, or the cart / wishlist ids (pool_kind="cart").
    Names are matched against the whole catalogue, so "remove the watch" never removes some other cart line."""
    pool = [p for p in (cat.get(i) for i in shown) if p]
    words, only_gender = _words(t, cat)
    if only_gender and (pool or focus is not None): words = []
    if words and multi:                                     # "compare the watch and the earbuds", "add the bottle and sunglasses"
        segs = [x for x in re.split(r"\s*(?:,|\band\b|\bvs\.?|\bversus\b|\bor\b|\bwith\b)\s*", t) if _words(x, cat)[0]]
        if len(segs) > 1:
            found, amb = [], False
            for seg in segs:
                h, a = _by_words(_words(seg, cat)[0], pool, cat, pool_kind)
                amb = amb or a
                found += [p for p in h if p not in found]
            if found: return found, amb
    if words:
        hit, amb = _by_words(words, pool, cat, pool_kind)
        if hit:
            if amb and re.search(r"\b(?:both|all|them|these|those|each)\b", t): return hit, False
            return hit, amb
    if not pool:
        f = cat.get(focus) if focus is not None else None
        return ([f], False) if f and re.search(r"\b(?:it|this|that|one)\b", t) else ([], False)
    if re.search(r"\b(?:both|all of (?:them|these|those)|them|these|those|all)\b", t): return pool, False
    for w, i in ORD.items():
        if re.search(rf"\b{w}\b", t): return ([pool[i]] if -len(pool) <= i < len(pool) else []), False
    if re.search(r"\b(?:cheapest|least expensive|lowest price|cheaper (?:one|option)|the cheaper)\b", t): return [min(pool, key=lambda p: p["price"])], False
    if re.search(r"\b(?:most expensive|priciest|highest price|pricier (?:one|option)|the pricier|more expensive (?:one|option))\b", t): return [max(pool, key=lambda p: p["price"])], False
    f = cat.get(focus) if focus is not None else None
    if re.search(r"\b(?:it|this|that|one)\b", t) or len(pool) == 1:
        if f and (f in pool or pool_kind != "cart"): return [f], False
        if len(pool) == 1: return pool, False
    return [], False
