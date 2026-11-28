/* ===== STORE SETTINGS ===== */
const WHATSAPP = "923701689633";
const CURRENCY = "Rs. ";

const STORE = {
  name: "MyStore",
  email: "usaid.amdani22@gmail.com",
  phone: "+92 370 1689633",
  address: "Karachi, Sindh, Pakistan",
  city: "Karachi",
  hours: "Mon to Sat, 10:00 am to 8:00 pm"
};

/* ===== CONNECTED SERVICES =====
   Local development uses these addresses. When you deploy, put your live HTTPS addresses here. */
const SERVICES = {
  tryon: "http://localhost:8000",      // virtual try-on service
  assistant: "http://localhost:8001"   // Sam voice/chat assistant
};

/* ===== AI SHOPPING ASSISTANT ===== */
const ASSISTANT = {
  name: "Sam",
  api: ""
};

/* ===== ALL PRODUCTS ===== */
/* Images must be inside the images folder. */

const PRODUCTS = [

  // ORIGINAL 18 PRODUCTS

  {id:1,name:"Smart Watch",cat:"Electronics",price:4999,old:6499,img:"smart-watch.jpg"},
  {id:2,name:"Wireless Earbuds",cat:"Electronics",price:3499,old:4299,img:"wireless-earbuds.jpg"},
  {id:3,name:"Men's Cotton T-Shirt",cat:"Fashion",price:1299,img:"mens-tshirt.jpg",tryon:true,gender:"m"},
  {id:4,name:"Women's Handbag",cat:"Fashion",price:2999,old:3799,img:"womens-handbag.jpg"},
  {id:5,name:"Running Shoes",cat:"Fashion",price:4499,img:"running-shoes.jpg"},
  {id:6,name:"Laptop Backpack",cat:"Accessories",price:2499,img:"backpack.jpg"},
  {id:7,name:"Sunglasses",cat:"Accessories",price:1799,old:2299,img:"sunglasses.jpg",tryon:true,gender:"m"},
  {id:8,name:"Steel Water Bottle",cat:"Home",price:999,img:"water-bottle.jpg"},
  {id:9,name:"Men's Black Hoodie",cat:"Fashion",price:2499,img:"black-hoodie.jpg",tryon:true,gender:"m"},
  {id:10,name:"Men's Grey Hoodie",cat:"Fashion",price:2699,img:"grey-hoodie.jpg",tryon:true,gender:"m"},
  {id:11,name:"Men's Denim Jacket",cat:"Fashion",price:3499,img:"denim-jacket.jpg",tryon:true,gender:"m"},
  {id:12,name:"Men's Beige Sweatshirt",cat:"Fashion",price:2299,img:"beige-sweatshirt.jpg",tryon:true,gender:"m"},
  {id:13,name:"Men's White Oversized T-Shirt",cat:"Fashion",price:1499,img:"white-oversized-tshirt.jpg",tryon:true,gender:"m"},
  {id:14,name:"Men's Casual Blue Shirt",cat:"Fashion",price:1999,img:"blue-casual-shirt.jpg",tryon:true,gender:"m"},
  {id:15,name:"Men's Black Jacket",cat:"Fashion",price:3999,img:"black-jacket.jpg",tryon:true,gender:"m"},
  {id:16,name:"Aviator Sunglasses",cat:"Accessories",price:2499,img:"sunglasses-aviator.jpg",tryon:true,gender:"m"},
  {id:17,name:"Square Sunglasses",cat:"Accessories",price:1999,img:"sunglasses-square.jpg",tryon:true,gender:"m"},
  {id:18,name:"Wayfarer Sunglasses",cat:"Accessories",price:1799,img:"sunglasses-wayfarer.jpg",tryon:true,gender:"m"},

  // 30 NEW PRODUCTS - JPG IMAGES
  {id:19,name:"Women's Floral Blouse",cat:"Fashion",price:2199,img:"women-floral-blouse.jpg",tags:"women blouse floral top shirt fashion",tryon:true,gender:"f"},
  {id:20,name:"Women's Pink Crop Top",cat:"Fashion",price:1599,img:"women-pink-crop-top.jpg",tags:"women crop top pink shirt fashion",tryon:true,gender:"f"},
  {id:21,name:"Women's White Casual Shirt",cat:"Fashion",price:2399,img:"women-white-shirt.jpg",tags:"women shirt white casual fashion",tryon:true,gender:"f"},
  {id:22,name:"Women's Black Hoodie",cat:"Fashion",price:2799,img:"women-black-hoodie.jpg",tags:"women hoodie black sweatshirt fashion",tryon:true,gender:"f"},
  {id:23,name:"Women's Denim Jacket",cat:"Fashion",price:3699,img:"women-denim-jacket.jpg",tags:"women denim jacket outerwear fashion",tryon:true,gender:"f"},
  {id:24,name:"Women's Summer Frock",cat:"Fashion",price:3299,img:"women-summer-frock.jpg",tags:"women dress frock summer floral fashion",tryon:true,gender:"f"},
  {id:25,name:"Women's Knit Sweater",cat:"Fashion",price:2999,img:"women-knit-sweater.jpg",tags:"women sweater knit winter fashion",tryon:true,gender:"f"},
  {id:26,name:"Men's Navy Polo Shirt",cat:"Fashion",price:1899,img:"men-navy-polo.jpg",tags:"men polo shirt navy fashion",tryon:true,gender:"m"},
  {id:27,name:"Men's Red Hoodie",cat:"Fashion",price:2599,img:"men-red-hoodie.jpg",tags:"men hoodie red sweatshirt fashion",tryon:true,gender:"m"},
  {id:28,name:"Men's Grey Joggers",cat:"Fashion",price:1999,img:"men-grey-joggers.jpg",tags:"men joggers trousers pants fashion",tryon:true,gender:"m"},
  {id:29,name:"Men's Formal Shirt",cat:"Fashion",price:2299,img:"men-formal-shirt.jpg",tags:"men formal shirt office fashion",tryon:true,gender:"m"},
  {id:30,name:"Men's Cargo Pants",cat:"Fashion",price:2499,img:"men-cargo-pants.jpg",tags:"men cargo pants trousers fashion",tryon:true,gender:"m"},
  {id:31,name:"Men's Puffer Jacket",cat:"Fashion",price:4999,img:"men-puffer-jacket.jpg",tags:"men puffer jacket winter outerwear fashion",tryon:true,gender:"m"},
  {id:32,name:"Women's Running Shoes",cat:"Fashion",price:4799,img:"women-running-shoes.jpg",tags:"women running shoes sneakers footwear"},
  {id:33,name:"Men's Casual Sneakers",cat:"Fashion",price:3999,img:"men-sneakers.jpg",tags:"men sneakers shoes footwear"},
  {id:34,name:"Women's Tote Bag",cat:"Accessories",price:2799,img:"women-tote-bag.jpg",tags:"women tote handbag bag accessories"},
  {id:35,name:"Leather Wallet",cat:"Accessories",price:1499,img:"leather-wallet.jpg",tags:"wallet leather accessories men"},
  {id:36,name:"Silver Pendant Necklace",cat:"Accessories",price:1899,img:"silver-necklace.jpg",tags:"silver necklace jewellery pendant"},
  {id:37,name:"Rose Gold Watch",cat:"Accessories",price:5999,img:"rose-gold-watch.jpg",tags:"watch rose gold accessories"},
  {id:38,name:"Round Frame Glasses",cat:"Accessories",price:2199,img:"round-glasses.jpg",tags:"round glasses eyewear sunglasses accessories",tryon:true,gender:"m"},
  {id:39,name:"Cat Eye Sunglasses",cat:"Accessories",price:2399,img:"cat-eye-sunglasses.jpg",tags:"cat eye sunglasses eyewear women accessories",tryon:true,gender:"f"},
  {id:40,name:"Wireless Keyboard",cat:"Electronics",price:2999,img:"wireless-keyboard.jpg",tags:"wireless keyboard computer electronics"},
  {id:41,name:"Bluetooth Speaker",cat:"Electronics",price:3499,img:"bluetooth-speaker.jpg",tags:"bluetooth speaker audio electronics"},
  {id:42,name:"Power Bank 20000mAh",cat:"Electronics",price:4499,img:"power-bank.jpg",tags:"power bank charger electronics"},
  {id:43,name:"USB-C Fast Charger",cat:"Electronics",price:1799,img:"usb-c-charger.jpg",tags:"usb c charger adapter electronics"},
  {id:44,name:"Laptop Stand",cat:"Electronics",price:2499,img:"laptop-stand.jpg",tags:"laptop stand computer accessories electronics"},
  {id:45,name:"Ceramic Coffee Mug",cat:"Home",price:799,img:"coffee-mug.jpg",tags:"ceramic coffee mug kitchen home"},
  {id:46,name:"Desk Lamp",cat:"Home",price:1999,img:"desk-lamp.jpg",tags:"desk lamp lighting home office"},
  {id:47,name:"Cotton Bedsheet Set",cat:"Home",price:3299,img:"bedsheet.jpg",tags:"cotton bedsheet bedding home"},
  {id:48,name:"Travel Duffel Bag",cat:"Accessories",price:2599,img:"duffel-bag.jpg",tags:"travel duffel bag luggage accessories"}

];
