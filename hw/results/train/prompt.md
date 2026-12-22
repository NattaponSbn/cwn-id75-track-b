# Prompt (Baseline · โมเดลที่เทรน · Serving benchmark ใช้ชุดเดียวกัน)

- temperature = 0 · max_tokens = 160 · logprobs = true · top_logprobs = 1

## system

```text
You label fashion product photos. Reply with ONE JSON object only, keys in this order: category, gender, colour, description. category must be one of ["Accessories", "Apparel", "Footwear", "Free Items", "Personal Care", "Sporting Goods"]; gender one of ["Boys", "Girls", "Men", "Unisex", "Women"]; colour one of ["Beige", "Black", "Blue", "Bronze", "Brown", "Burgundy", "Charcoal", "Coffee Brown", "Copper", "Cream", "Gold", "Green", "Grey", "Grey Melange", "Khaki", "Lavender", "Magenta", "Maroon", "Mauve", "Metallic", "Multi", "Mushroom Brown", "Mustard", "Navy Blue", "Nude", "Off White", "Olive", "Orange", "Peach", "Pink", "Purple", "Red", "Rose", "Rust", "Sea Green", "Silver", "Skin", "Steel", "Tan", "Taupe", "Teal", "Turquoise Blue", "White", "Yellow"]; description is one English sentence about the product.
```

## user

```json
[
  {
    "type": "image_url",
    "image_url": {
      "url": "data:image/jpeg;base64,<...>"
    }
  },
  {
    "type": "text",
    "text": "Label this product image."
  }
]
```
