import os
from PIL import Image, ImageDraw, ImageFont

def generate_logo():
    # Make a 256x256 image for a high-quality icon
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0)) # Transparent base, we will draw black circle
    draw = ImageDraw.Draw(img)
    
    # Rounded black square or circular background
    draw.ellipse([10, 10, 246, 246], fill="#0a0a0a", outline="#22c55e", width=6)
    
    # Try finding a bold default system font, otherwise falls back to basic
    font = None
    font_paths = [
        "C:\\Windows\\Fonts\\arialbd.ttf", # Arial Bold
        "C:\\Windows\\Fonts\\segoeuib.ttf", # Segoe UI Bold
        "C:\\Windows\\Fonts\\impact.ttf" # Impact
    ]
    for path in font_paths:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, 150)
                break
            except IOError:
                pass
                
    if not font:
        font = ImageFont.load_default()

    # Draw the uppercase T (in vibrant green) centered
    # Using textbbox to precisely center T
    left, top, right, bottom = draw.textbbox((0, 0), "T", font=font)
    text_width = right - left
    text_height = bottom - top
    
    x = (256 - text_width) // 2 - left
    y = (256 - text_height) // 2 - top
    
    draw.text((x, y), "T", fill="#22c55e", font=font)
    
    # Save as .ico
    img.save("tesserax.ico", format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
    print("tesserax.ico generated successfully!")

if __name__ == "__main__":
    generate_logo()
