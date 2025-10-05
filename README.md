# Python Yandex Market Scraper 🛍️

*A Python Scholar Project for Yandex Market Data Extraction - Alpha Release*

## 📋 Overview

This is a comprehensive web scraping tool for extracting product data from Yandex Market (market.yandex.ru). Built as a Python scholar project, it demonstrates advanced web scraping techniques, data processing, and database management.

**Version**: Alpha 1.0  
**Status**: Functional with ongoing improvements

## ⚠️ Alpha Release Notice

This is an alpha release of the scraper. The core functionality is working, but users should be aware that:

- Some features may require further optimization
- Yandex Market layout changes may break functionality
- Performance tuning is ongoing
- Error handling is continuously being improved

## ✨ Features

- **🌐 Dual Scraping Methods**: Uses both Selenium (for JavaScript-heavy content) and Requests (as fallback)
- **📊 Multiple Data Extraction**: HTML parsing, JSON data extraction, and link-based fallback
- **💾 SQLite Database**: Structured storage with categories and products tables
- **🔍 Advanced Search**: Search products by keyword, price range, or rating
- **📈 Data Analysis**: Statistics, filtering, and export capabilities
- **🛡️ Error Resilient**: Comprehensive error handling and retry mechanisms
- **🎯 Smart Waiting**: Intelligent page loading detection for dynamic content

## 🚀 Installation

1. Clone the repository:
```bash
git clone https://github.com/SirAndrewGotham/Python_YM_Scraper.git
cd Python_YM_Scraper
```

2. Install required dependencies:

### Install all dependencies
```bash
pip install -r requirements.txt
```

### Or install them individually:
```bash
pip install requests beautifulsoup4 selenium fake-useragent lxml
```

### You'll also need ChromeDriver for Selenium:
#### On macOS:
```bash
brew install chromedriver
```

#### On Windows:
#### Download from https://chromedriver.chromium.org/
#### And add to your PATH

#### On Linux:
```bash
sudo apt-get install chromium-chromedriver
```

### Dependencies

- `requests` - HTTP requests
- `beautifulsoup4` - HTML parsing
- `selenium` - Browser automation
- `fake-useragent` - Random user agents
- `sqlite3` - Database (built-in)

## 💻 Usage

### Basic Usage

Run the interactive menu:
```bash
python yandex_market_scraper.py
```

### Menu Options

1. **Scrape Category** - Extract products from a Yandex Market category
2. **Display Statistics** - Show scraping statistics and data overview
3. **Search Products** - Find products by keyword in the database
4. **Products by Price Range** - Filter products by price
5. **Top Rated Products** - Show highest-rated products
6. **Export to CSV** - Export data for external analysis
7. **Backup Database** - Create database backups
8. **Cleanup Database** - Fix problematic records
9. **Exit** - Close the application

### Example Category URLs

- Clothing & Accessories: `https://market.yandex.ru/catalog--odezhda-obuv-i-aksessuary/54432/list`
- Electronics: `https://market.yandex.ru/catalog--elektronika/54410`
- Home Appliances: `https://market.yandex.ru/catalog--bytovaia-tekhnika/54419`

## 🗃️ Project Structure

```
Python_YM_Scraper/
├── yandex_market_scraper.py  # Main scraper class and application
├── yandex_market.db          # SQLite database (created automatically)
├── requirements.txt          # Python dependencies
├── README.md                 # This file
└── debug_page_*.html        # Debug files (generated during scraping)
```

## 📊 Database Schema

### Categories Table
- `id` - Primary key
- `name` - Category name
- `url` - Category URL
- `created_at` - Timestamp

### Products Table
- `id` - Primary key
- `category_id` - Foreign key to categories
- `name` - Product name
- `price` - Product price
- `currency` - Currency (default: RUB)
- `brand` - Product brand
- `rating` - User rating (0-5)
- `review_count` - Number of reviews
- `description` - Product description
- `product_url` - Direct product link
- `image_url` - Product image URL
- `created_at` - Timestamp

## 🔧 Advanced Features

### Smart Page Loading
The scraper uses multiple strategies to ensure pages are fully loaded:
- Document ready state detection
- Yandex Market-specific element waiting
- Fallback content detection
- Multiple scroll triggers for lazy loading

### Data Validation
- Product name validation and cleaning
- Brand extraction from product names
- JSON data safety checks
- Duplicate prevention

## 🐛 Known Limitations (Alpha)

- May require adjustments for Yandex Market layout changes
- Some product fields may not be captured in all cases
- Performance optimization ongoing
- Error messages may need refinement

## 🤝 Contributing

This is an alpha release - contributions and feedback are welcome! Please feel free to:

- Report bugs or issues
- Suggest improvements
- Submit pull requests for enhancements

## 📝 License

This project is for educational purposes as part of a Python scholar project. Please ensure compliance with Yandex Market's terms of service when using this tool.

## 👨‍💻 Author

**SirAndrewGotham**  
GitHub: [https://github.com/SirAndrewGotham](https://github.com/SirAndrewGotham)

---

**Note**: This is an alpha release. Please respect website terms of service and rate limiting when web scraping. This tool is designed for educational purposes.
