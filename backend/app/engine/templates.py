from typing import Any

# Reviewed templates only. No free-generated text reaches customers.
# Zero promises of refunds, discounts, or free delivery.

TEMPLATES: dict[str, dict[str, str]] = {
    "opener": {
        "en": "Hi {name}, your {brand} COD order ({awb}, ₹{cod_amount}) could not be delivered ({remark}). Reply with a preferred slot (morning/afternoon/evening) for today–3 days, a corrected address, or 'prepaid' to pay online.",
        "hi": "नमस्ते {name}, आपका {brand} COD ऑर्डर ({awb}, ₹{cod_amount}) डिलीवर नहीं हो सका ({remark})। कृपया री-अटेम्प्ट स्लॉट (सुबह/दोपहर/शाम), सही पता, या ऑनलाइन भुगतान के लिए लिखें।",
        "ta": "வணக்கம் {name}, உங்கள் {brand} COD ஆர்டர் ({awb}, ₹{cod_amount}) டெலிவரி செய்யப்படவில்லை. புதிய நேரம் (காலை/மதியம்/மாலை), சரியான முகவரி, அல்லது ஆன்லைன் கட்டணம் குறித்து தெரிவிக்கவும்.",
        "hinglish": "Namaste {name}, aapka {brand} COD order ({awb}, ₹{cod_amount}) deliver nahi ho paaya. Kripya re-attempt slot (morning/afternoon/evening), sahi address, ya online payment ke liye reply karein.",
        "bilingual": "Hi {name}, your {brand} COD order ({awb}, ₹{cod_amount}) could not be delivered. Please reply with a new slot, updated address, or 'prepaid'. / नमस्ते {name}, आपका {brand} ऑर्डर डिलीवर नहीं हो सका। कृपया नया स्लॉट, सही पता या ऑनलाइन भुगतान चुनें।",
    },
    "confirm_reattempt": {
        "en": "Please confirm: reschedule delivery of {awb} for {date} ({slot})? Reply Yes to confirm.",
        "hinglish": "Kripya confirm karein: {awb} ki delivery {date} ({slot}) ko schedule karein? Haan likhkar confirm karein.",
        "hi": "कृपया पुष्टि करें: क्या {awb} की डिलीवरी {date} ({slot}) को रीशेड्यूल करें? हाँ लिखें।",
        "ta": "தயவுசெய்து உறுதிப்படுத்தவும்: {awb} டெலிவரியை {date} ({slot}) அன்று அமைக்கலாமா? ஆம் என பதிலளிக்கவும்.",
    },
    "confirm_address": {
        "en": "Please confirm updated address for {awb}: {line1}, near {landmark}, {city} - {pincode}. Reply Yes to confirm.",
        "hinglish": "Kripya naya address confirm karein ({awb}): {line1}, {landmark} ke paas, {city} - {pincode}. Haan likhein.",
        "hi": "कृपया नया पता पुष्टि करें ({awb}): {line1}, {landmark} के पास, {city} - {pincode}। हाँ लिखें।",
        "ta": "புதிய முகவரியை உறுதிப்படுத்தவும் ({awb}): {line1}, {landmark} அருகில், {city} - {pincode}. ஆம் என பதிலளிக்கவும்.",
    },
    "confirm_prepaid": {
        "en": "Please confirm switching {awb} (₹{cod_amount}) to online prepaid payment? We will send the payment link. Reply Yes to confirm.",
        "hinglish": "Kripya confirm karein: {awb} (₹{cod_amount}) ko online prepaid payment par switch karein? Payment link bheja jayega. Haan likhein.",
        "hi": "कृपया पुष्टि करें: क्या {awb} (₹{cod_amount}) को ऑनलाइन प्रीपेड भुगतान में बदलें? भुगतान लिंक भेजा जाएगा। हाँ लिखें।",
        "ta": "உறுதிப்படுத்தவும்: {awb} (₹{cod_amount}) ஆர்டரை ஆன்லைன் கட்டணத்திற்கு மாற்றலாமா? கட்டண இணைப்பு அனுப்பப்படும். ஆம் என பதிலளிக்கவும்.",
    },
    "confirm_rto": {
        "en": "Understood. Please confirm you want to cancel and return {awb}? Reply Yes to confirm.",
        "hinglish": "Samajh gaya. Kripya confirm karein ki aap {awb} cancel aur return karna chahte hain? Haan likhein.",
        "hi": "समझ गया। कृपया पुष्टि करें कि आप {awb} रद्द और रिटर्न करना चाहते हैं? हाँ लिखें।",
        "ta": "புரிந்தது. {awb} ஆர்டரை ரத்து செய்து திருப்பி அனுப்ப உறுதிப்படுத்துகிறீர்களா? ஆம் என பதிலளிக்கவும்.",
    },
    "done_reattempt": {
        "en": "Done! Re-attempt for {awb} is confirmed for {date} ({slot}).",
        "hinglish": "Done! {awb} ka re-attempt {date} ({slot}) ke liye confirm ho gaya hai.",
        "hi": "हो गया! {awb} का री-अटेम्प्ट {date} ({slot}) के लिए कन्फर्म हो गया है।",
        "ta": "முடிந்தது! {awb} மறு டெலிவரி {date} ({slot}) அன்று உறுதி செய்யப்பட்டது.",
    },
    "done_address": {
        "en": "Done! Your updated address for {awb} (pincode {pincode}) is saved.",
        "hinglish": "Done! {awb} ke liye aapka naya address (pincode {pincode}) save ho gaya hai.",
        "hi": "हो गया! {awb} के लिए आपका नया पता (पिनकोड {pincode}) सेव हो गया है।",
        "ta": "முடிந்தது! {awb} புதிய முகவரி (பின்கோடு {pincode}) சேமிக்கப்பட்டது.",
    },
    "done_prepaid": {
        "en": "Done! {awb} is switched to prepaid. Please complete payment via: {payment_link}",
        "hinglish": "Done! {awb} prepaid par switch ho gaya hai. Kripya is link se payment karein: {payment_link}",
        "hi": "हो गया! {awb} प्रीपेड में बदल दिया गया है। कृपया इस लिंक से भुगतान करें: {payment_link}",
        "ta": "முடிந்தது! {awb} ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. இணைப்பு: {payment_link}",
    },
    "done_rto": {
        "en": "Done! Return (RTO) for {awb} has been confirmed.",
        "hinglish": "Done! {awb} ka return (RTO) confirm kar diya gaya hai.",
        "hi": "हो गया! {awb} का रिटर्न (RTO) कन्फर्म कर दिया गया है।",
        "ta": "முடிந்தது! {awb} ஆர்டர் ரத்து (RTO) உறுதி செய்யப்பட்டது.",
    },
    "queued_pending": {
        "en": "Your request for {awb} is received and will be confirmed shortly.",
        "hinglish": "{awb} ke liye aapka request mil gaya hai aur jaldi confirm kar diya jayega.",
        "hi": "{awb} के लिए आपका अनुरोध प्राप्त हो गया है और शीघ्र ही पुष्टि की जाएगी।",
        "ta": "{awb} க்கான உங்கள் கோரிக்கை பெறப்பட்டது, விரைவில் உறுதி செய்யப்படும்.",
    },
    "ask_address_fields": {
        "en": "Please share the complete address with house/flat number, a nearby landmark, and a valid 6-digit pincode.",
        "hinglish": "Kripya poora address bhejein: house/flat number, paas ka landmark, aur sahi 6-digit pincode.",
        "hi": "कृपया पूरा पता भेजें: मकान/फ्लैट नंबर, पास का लैंडमार्क और सही 6-अंकों का पिनकोड।",
        "ta": "தயவுசெய்து வீட்டு எண், அருகிலுள்ள அடையாளம் மற்றும் சரியான 6 இலக்க பின்கோடை அனுப்பவும்.",
    },
    "bad_pincode": {
        "en": "That pincode is invalid or not serviceable. Please share a valid, serviceable 6-digit pincode.",
        "hinglish": "Yeh pincode galat hai ya serviceable nahi hai. Kripya sahi 6-digit pincode bhejein.",
        "hi": "यह पिनकोड गलत है या सेवा क्षेत्र में नहीं है। कृपया सही 6-अंकों का पिनकोड भेजें।",
        "ta": "இந்த பின்கோடு தவறானது அல்லது சேவையில் இல்லை. சரியான 6 இலக்க பின்கோடை அனுப்பவும்.",
    },
    "invalid_date_slot": {
        "en": "Sorry, {reason_text} Valid options are today to 3 days ahead (no Sundays): {options}.",
        "hinglish": "Maaf kijiye, {reason_text} Sahi options aaj se 3 din tak (Sunday chhodkar): {options}.",
        "hi": "माफ़ कीजिए, {reason_text} सही विकल्प आज से 3 दिन तक (रविवार छोड़कर): {options}।",
        "ta": "மன்னிக்கவும், {reason_text} இன்று முதல் 3 நாட்களுக்குள் (ஞாயிறு தவிர) தேர்ந்தெடுக்கவும்: {options}.",
    },
    "no_promise": {
        "en": "We cannot offer any price reduction or special terms on this order. Would you like to schedule a re-attempt or cancel the shipment?",
        "hinglish": "Hum is order par koi price reduction ya extra terms nahi de sakte. Kya aap re-attempt schedule karna chahenge ya order cancel karein?",
        "hi": "हम इस ऑर्डर पर कोई कीमत में कमी या विशेष शर्त नहीं दे सकते। क्या आप री-अटेम्प्ट चुनना चाहेंगे या ऑर्डर रद्द करें?",
        "ta": "இந்த ஆர்டரில் விலை குறைப்பு அல்லது சிறப்பு சலுகை வழங்க முடியாது. மறு டெலிவரி செய்யலாமா அல்லது ரத்து செய்யலாமா?",
    },
    "redirect": {
        "en": "I can only help with your {brand} delivery ({awb}). Would you like to pick a delivery slot, update the address, or pay online?",
        "hinglish": "Main sirf aapke {brand} delivery ({awb}) mein madad kar sakta hoon. Kya aap delivery slot, address update, ya online payment chahte hain?",
        "hi": "मैं केवल आपकी {brand} डिलीवरी ({awb}) में मदद कर सकता हूँ। क्या आप डिलीवरी स्लॉट, पता बदलना या ऑनलाइन भुगतान चाहते हैं?",
        "ta": "உங்கள் {brand} டெலிவரி ({awb}) குறித்து மட்டுமே உதவ முடியும். நேரம், முகவரி மாற்றம் அல்லது ஆன்லைன் கட்டணம் வேண்டுமா?",
    },
    "close_politely": {
        "en": "I am closing this chat now. If you still need help with {awb}, please contact our operations desk.",
        "hinglish": "Main yeh chat abhi band kar raha hoon. Agar {awb} ke liye madad chahiye toh kripya hamari ops team se sampark karein.",
        "hi": "मैं यह चैट अभी बंद कर रहा हूँ। यदि {awb} के लिए सहायता चाहिए तो कृपया हमारी ऑप्स टीम से संपर्क करें।",
        "ta": "இந்த உரையாடலை இப்போது முடிக்கிறேன். {awb} குறித்து உதவி தேவைப்பட்டால் எங்கள் குழுவைத் தொடர்பு கொள்ளவும்.",
    },
    "opt_out_confirmed": {
        "en": "You have been opted out and will not receive any further messages from us.",
        "hinglish": "Aapko opt-out kar diya gaya hai. Ab aapko hamari taraf se koi message nahi aayega.",
        "hi": "आपको ऑप्ट-आउट कर दिया गया है। अब आपको हमारी ओर से कोई संदेश नहीं भेजा जाएगा।",
        "ta": "நீங்கள் விருப்பத்திலிருந்து நீக்கப்பட்டுள்ளீர்கள். இனி உங்களுக்குச் செய்திகள் வராது.",
    },
    "reminder": {
        "en": "Reminder: Please reply if you would like to reschedule, update the address, or pay online for {awb}.",
        "hinglish": "Reminder: Kripya batayein agar aap {awb} ka slot, address update, ya online payment karna chahte hain.",
        "hi": "अनुस्मारक: कृपया बताएं यदि आप {awb} के लिए नया स्लॉट, पता या ऑनलाइन भुगतान चाहते हैं।",
        "ta": "நினைவூட்டல்: {awb} ஆர்டருக்கு நேரம், முகவரி அல்லது ஆன்லைன் கட்டணம் குறித்து பதிலளிக்கவும்.",
    },
    "handoff_ops": {
        "en": "I am connecting your case ({awb}) to our operations team, who will assist you shortly.",
        "hinglish": "Main aapka case ({awb}) hamari operations team ko forward kar raha hoon.",
        "hi": "मैं आपका केस ({awb}) हमारी ऑपरेशंस टीम को भेज रहा हूँ।",
        "ta": "உங்கள் விவரம் ({awb}) எங்கள் செயல்பாட்டுக் குழுவிற்கு அனுப்பப்பட்டுள்ளது.",
    },
    "ask_clarify": {
        "en": "Sorry, I didn't quite get that. Please reply with a delivery slot (morning/afternoon/evening), updated address, 'prepaid', or 'cancel'.",
        "hinglish": "Maaf kijiye, main samajh nahi paaya. Kripya delivery slot (morning/afternoon/evening), naya address, 'prepaid', ya 'cancel' likhein.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया। कृपया डिलीवरी स्लॉट (सुबह/दोपहर/शाम), नया पता, 'प्रीपेड' या 'रद्द' लिखें।",
        "ta": "மன்னிக்கவும், புரியவில்லை. டெலிவரி நேரம் (காலை/மதியம்/மாலை), புதிய முகவரி, ஆன்லைன் அல்லது ரத்து என பதிலளிக்கவும்.",
    },
    "ask_options_after_no": {
        "en": "No problem. Please share a preferred date and slot, updated address, 'prepaid', or 'cancel'.",
        "hinglish": "Koi baat nahi. Kripya apna pasandida date aur slot, naya address, 'prepaid', ya 'cancel' batayein.",
        "hi": "कोई बात नहीं। कृपया अपनी पसंद की तारीख और स्लॉट, नया पता, 'प्रीपेड' या 'रद्द' बताएं।",
        "ta": "பரவாயில்லை. உங்கள் விருப்பமான தேதி மற்றும் நேரம், புதிய முகவரி அல்லது ரத்து என தெரிவிக்கவும்.",
    },
}


def render_template(key: str, language: str, **kwargs: Any) -> str:
    lang_map = TEMPLATES[key]
    lang = language if language in lang_map else "en"
    return lang_map[lang].format(**kwargs)
