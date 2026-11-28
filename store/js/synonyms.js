/* ===== SEARCH WORDS: customer jo word likhe -> product ke naam/category ka word =====
   Shop search aur chatbot (Sam) dono yahi list use karte hain. Naya product add karein to zarurat ho to yahan words badha dein.
   Left side: word jo product name ya category mein hai. Right side: dusre words jo customer use kar sakta hai. */
const SYNONYMS = {
  watch: ["smartwatch", "ghari", "ghadi", "timepiece"],
  earbuds: ["earphones", "headphones", "airpods", "buds", "earbud", "headset", "handsfree", "earpods"],
  "t-shirt": ["tshirt", "tee", "shirt"],
  handbag: ["bag", "purse", "clutch"],
  backpack: ["bag", "rucksack", "schoolbag"],
  shoes: ["shoe", "sneakers", "trainers", "joota", "jootay", "joote", "footwear"],
  sunglasses: ["shades", "glasses", "goggles", "chashma", "eyewear"],
  bottle: ["flask", "tumbler"],
  electronics: ["gadgets", "gadget", "tech", "electronic"],
  fashion: ["clothes", "clothing", "kapre", "kapray", "apparel", "wear"],
  accessories: ["accessory"],
  home: ["kitchen", "household"],
  men: ["man", "male", "gents", "mard", "boys", "him"],
  women: ["woman", "female", "ladies", "lady", "girls", "aurat", "her"]
};
/* In words ko search mein ignore kiya jata hai */
const SEARCH_STOPWORDS = ["a", "an", "the", "for", "me", "my", "show", "find", "i", "want", "need", "some", "any", "with", "and", "of", "in", "on", "to", "please", "do", "you", "have", "looking", "is", "are", "get", "buy", "item", "items", "product", "products", "something", "all", "your", "what", "which", "mujhe", "chahiye", "dikhao"];
