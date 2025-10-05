"""
Python Yandex Market Scraper - Alpha Release
============================================

A comprehensive web scraping tool for extracting product data from Yandex Market (market.yandex.ru).
This project demonstrates advanced web scraping techniques, data processing, and database management.

Version: Alpha 1.0
Status: Functional with ongoing improvements

Features:
---------
- Dual scraping methods (Selenium + Requests fallback)
- Robust error handling and retry mechanisms
- SQLite database integration
- Multiple data extraction strategies
- Interactive command-line interface
- Data export and analysis capabilities
- Ethical scraping practices with rate limiting

Project Structure:
------------------
- YandexMarketScraper class: Main scraper with all functionality
- Database operations: SQLite storage and management
- Data extraction: HTML parsing, JSON extraction, fallback methods
- User interface: Interactive menu system
- Utilities: Search, filtering, export, backup

Usage:
------
Run the script and use the interactive menu to:
1. Scrape product categories
2. Search and analyze collected data
3. Export data to CSV
4. Manage database backups

Example:
    python yandex_market_scraper.py

Known Limitations (Alpha):
--------------------------
- May require adjustments for Yandex Market layout changes
- Some product fields may not be captured in all cases
- Performance optimization ongoing

Author: SirAndrewGotham
GitHub: https://github.com/SirAndrewGotham/Python_YM_Scraper

Note: This project is for educational purposes. Please respect website terms of service.
"""

import requests
from bs4 import BeautifulSoup
import sqlite3
import os
from urllib.parse import urljoin, urlparse
import time
import random
import csv
import json
import re
import logging

# Configure logging to suppress unnecessary messages
logging.getLogger('selenium').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('fake_useragent').setLevel(logging.ERROR)
os.environ['WDM_LOG_LEVEL'] = '0'

try:
    from fake_useragent import UserAgent
    ua = UserAgent()
except ImportError:
    print("fake-useragent not available, using default user agents")
    class FallbackUA:
        def random(self):
            user_agents = [
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            ]
            return random.choice(user_agents)
    ua = FallbackUA()

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException


class YandexMarketScraper:
    """
    Main scraper class for Yandex Market product data extraction.

    This class handles:
    - Web page retrieval using Selenium and Requests
    - Product data parsing and extraction
    - Database operations and data management
    - Error handling and fallback strategies

    Attributes:
        db_name (str): SQLite database filename
        base_url (str): Yandex Market base URL
        use_selenium (bool): Whether to use Selenium for JS-heavy content
    """

    def __init__(self, db_name='yandex_market.db', use_selenium=True):
        self.db_name = db_name
        self.base_url = 'https://market.yandex.ru'
        self.ua = ua
        self.session = requests.Session()
        self.use_selenium = use_selenium
        self.driver = None
        self.init_database()

        if self.use_selenium:
            self.init_selenium()

    def init_selenium(self):
        """Initialize Selenium WebDriver"""
        try:
            chrome_options = Options()
            chrome_options.add_argument('--headless=new')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            chrome_options.add_argument(f'--user-agent={self.ua.random}')

            # Additional options for better stability
            chrome_options.add_argument('--disable-extensions')
            chrome_options.add_argument('--disable-plugins')

            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            self.driver.implicitly_wait(10)
            print("✓ Selenium WebDriver initialized successfully")
        except Exception as e:
            print(f"✗ Failed to initialize Selenium: {e}")
            print("Falling back to requests-only mode")
            self.use_selenium = False

    def init_database(self):
        """Initialize SQLite database with required tables"""
        try:
            conn = sqlite3.connect(self.db_name)
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA encoding = 'UTF-8'")
            cursor = conn.cursor()

            cursor.execute('''
                           CREATE TABLE IF NOT EXISTS categories (
                                                                     id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                     name TEXT NOT NULL,
                                                                     url TEXT UNIQUE,
                                                                     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                           )
                           ''')

            cursor.execute('''
                           CREATE TABLE IF NOT EXISTS products (
                                                                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                   category_id INTEGER,
                                                                   name TEXT NOT NULL,
                                                                   price DECIMAL(10,2),
                               currency TEXT,
                               brand TEXT,
                               rating REAL,
                               review_count INTEGER,
                               description TEXT,
                               product_url TEXT,
                               image_url TEXT,
                               created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                               FOREIGN KEY (category_id) REFERENCES categories (id)
                               )
                           ''')

            conn.commit()
            conn.close()
            print("✓ Database initialized successfully")
        except sqlite3.Error as e:
            print(f"✗ Database initialization error: {e}")

    def wait_for_page_load_complete(self, timeout=30):
        """Wait for page to completely load using multiple strategies"""
        try:
            wait = WebDriverWait(self.driver, timeout)

            # Strategy 1: Wait for document ready state
            def document_ready(driver):
                return driver.execute_script("return document.readyState") == "complete"

            # Strategy 2: Wait for specific Yandex Market elements
            def yandex_market_loaded(driver):
                # Check for various Yandex Market specific elements
                selectors = [
                    '[data-zone-name="product"]',
                    '[data-autotest-id="product-snippet"]',
                    '.cia-cs',
                    '.product-card',
                    '[data-zone-name="gridItem"]',
                    '[data-apiary-widget-name="@MarketNode/Grid"]',
                    '.grid-snippet'
                ]
                for selector in selectors:
                    try:
                        elements = driver.find_elements(By.CSS_SELECTOR, selector)
                        if elements:
                            return True
                    except:
                        continue
                return False

            # Strategy 3: Wait for any product-like content
            def any_products_visible(driver):
                try:
                    # Look for product names, prices, or images
                    product_indicators = [
                        driver.find_elements(By.CSS_SELECTOR, '[data-zone-name="title"]'),
                        driver.find_elements(By.CSS_SELECTOR, '[data-auto="snippet-title"]'),
                        driver.find_elements(By.CSS_SELECTOR, '[data-zone-name="price"]'),
                        driver.find_elements(By.CSS_SELECTOR, 'img[src*="avatars.mds.yandex.net"]')
                    ]
                    return any(len(indicator) > 0 for indicator in product_indicators)
                except:
                    return False

            print("⏳ Waiting for page to load...")

            # Wait for document ready
            wait.until(document_ready)
            print("✓ Document ready state complete")

            # Additional wait for dynamic content
            time.sleep(2)

            # Wait for Yandex Market specific content with retry logic
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    # Try the main content first
                    wait.until(yandex_market_loaded)
                    print("✓ Yandex Market content detected")
                    break
                except TimeoutException:
                    if attempt < max_retries - 1:
                        print(f"⚠ Attempt {attempt + 1} failed, retrying...")
                        # Try scrolling to trigger lazy loading
                        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight/3);")
                        time.sleep(1)
                        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
                        time.sleep(1)
                    else:
                        print("⚠ Using fallback detection method")
                        # Fallback: check for any products
                        wait.until(any_products_visible)
                        print("✓ Fallback: Some product content detected")

            # Final scroll and wait
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
            time.sleep(1)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)

            return True

        except Exception as e:
            print(f"⚠ Page load wait interrupted: {e}")
            return False

    def get_soup_selenium(self, url):
        """Get page content using Selenium for JavaScript rendering"""
        if not self.use_selenium or not self.driver:
            print("⚠ Selenium not available, falling back to requests")
            return self.get_soup_requests(url)

        try:
            print(f"🌐 Loading page with Selenium: {url}")

            # Navigate to the page
            self.driver.get(url)

            # Wait for page to load completely
            page_loaded = self.wait_for_page_load_complete(30)

            if not page_loaded:
                print("⚠ Page load detection incomplete, proceeding with current content")

            # Additional content loading triggers
            print("🔄 Triggering additional content loading...")

            # Multiple scrolls to trigger lazy loading
            scroll_positions = [0.2, 0.4, 0.6, 0.8, 1.0]
            for position in scroll_positions:
                self.driver.execute_script(f"window.scrollTo(0, document.body.scrollHeight * {position});")
                time.sleep(1)

            # Wait a bit more for any final content
            time.sleep(3)

            # Get the final page source
            page_source = self.driver.page_source

            # Save for debugging
            with open('debug_page_selenium.html', 'w', encoding='utf-8') as f:
                f.write(page_source)

            # Verify we have meaningful content
            soup = BeautifulSoup(page_source, 'html.parser')

            # Check if we actually got product content
            product_selectors = [
                '[data-zone-name="product"]',
                '[data-autotest-id="product-snippet"]',
                '.cia-cs',
                '.product-card'
            ]

            has_products = any(soup.select(selector) for selector in product_selectors)

            if not has_products:
                print("⚠ No product elements found in the parsed content")
                # Try to find any product-like elements as fallback
                fallback_selectors = ['h3', 'a[href*="/product/"]', '[data-zone-name="title"]']
                fallback_found = any(soup.select(selector) for selector in fallback_selectors)
                if fallback_found:
                    print("✓ Found some product-like elements using fallback selectors")
                else:
                    print("✗ No product-like elements found at all")

            print(f"✓ Page loaded successfully, content length: {len(page_source)} characters")
            return soup

        except TimeoutException as e:
            print(f"✗ Timeout loading page: {e}")
            # Try to get whatever content we have
            try:
                page_source = self.driver.page_source
                soup = BeautifulSoup(page_source, 'html.parser')
                print("⚠ Returning partial content due to timeout")
                return soup
            except:
                return self.get_soup_requests(url)

        except WebDriverException as e:
            print(f"✗ WebDriver error: {e}")
            return self.get_soup_requests(url)

        except Exception as e:
            print(f"✗ Unexpected Selenium error: {e}")
            return self.get_soup_requests(url)

    def get_soup_requests(self, url):
        """Get page content using requests (fallback)"""
        try:
            headers = {
                'User-Agent': self.ua.random,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Referer': 'https://yandex.ru/',
            }

            response = self.session.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'

            with open('debug_page_requests.html', 'w', encoding='utf-8') as f:
                f.write(response.text)

            print(f"✓ Requests fallback successful, content length: {len(response.text)}")
            return BeautifulSoup(response.content, 'html.parser')

        except requests.RequestException as e:
            print(f"✗ Error fetching {url}: {e}")
            return None

    def get_soup(self, url):
        """Get page content, using Selenium if available"""
        if self.use_selenium:
            return self.get_soup_selenium(url)
        else:
            return self.get_soup_requests(url)

    def extract_products_comprehensive(self, soup):
        """Comprehensive product extraction using multiple methods"""
        products = []

        print("🔍 Starting product extraction...")

        # Method 1: Direct HTML parsing (most reliable)
        html_products = self.extract_from_html_elements(soup)
        products.extend(html_products)
        print(f"✓ HTML parsing found {len(html_products)} products")

        # Method 2: JSON data extraction (with better filtering)
        if len(products) < 10:  # Only use JSON if we found few products
            json_products = self.extract_from_json_data_safe(soup)
            products.extend(json_products)
            print(f"✓ JSON extraction found {len(json_products)} products")

        # Method 3: Fallback - look for product links
        if len(products) == 0:
            link_products = self.extract_from_product_links(soup)
            products.extend(link_products)
            print(f"✓ Link extraction found {len(link_products)} products")

        # Remove duplicates based on name and clean data
        unique_products = []
        seen_names = set()
        for product in products:
            if self.is_valid_product(product) and product['name'] not in seen_names:
                # Clean the product data
                cleaned_product = self.clean_product_data(product)
                unique_products.append(cleaned_product)
                seen_names.add(product['name'])

        print(f"📊 Total unique products found: {len(unique_products)}")
        return unique_products

    def is_valid_product(self, product):
        """Validate that product data is clean and not containing JSON objects"""
        if not product.get('name'):
            return False

        # Check if name looks like JSON (starts with { or [)
        name = product['name']
        if name.strip().startswith(('{', '[', '<')):
            return False

        # Check if brand looks like JSON or is too long
        brand = product.get('brand', '')
        if isinstance(brand, str) and (brand.strip().startswith(('{', '[', '<')) or len(brand) > 100):
            return False

        # Check if name is reasonable length (not too short, not too long)
        if len(name) < 3 or len(name) > 200:
            return False

        return True

    def clean_product_data(self, product):
        """Clean and normalize product data"""
        cleaned = product.copy()

        # Clean name
        name = cleaned.get('name', '')
        if name:
            # Remove extra whitespace
            name = ' '.join(name.split())
            # Remove any obvious non-product text
            if name.startswith('http') or name.startswith('//'):
                name = 'Unknown Product'
            cleaned['name'] = name

        # Clean brand - use more sophisticated brand detection
        brand = cleaned.get('brand', '')
        if brand:
            if (isinstance(brand, str) and
                    not brand.strip().startswith(('{', '[', '<')) and
                    len(brand) <= 50):
                # Clean the brand name
                brand = ' '.join(brand.split())
                # If brand looks like it might be a first word from name, validate it
                if brand in name:
                    # Extract brand more intelligently from name
                    better_brand = self.extract_brand_from_name(name)
                    cleaned['brand'] = better_brand
                else:
                    cleaned['brand'] = brand
            else:
                # Extract brand from name if current brand is invalid
                cleaned['brand'] = self.extract_brand_from_name(name)
        else:
            # No brand provided, extract from name
            cleaned['brand'] = self.extract_brand_from_name(name)

        # Ensure brand is not too long
        if len(cleaned.get('brand', '')) > 50:
            cleaned['brand'] = cleaned['brand'][:50]

        return cleaned

    def extract_brand_from_name(self, name):
        """Extract brand from product name using common patterns"""
        if not name:
            return 'Unknown'

        # Common patterns where brand is usually first
        name_parts = name.split()
        if len(name_parts) == 0:
            return 'Unknown'

        # Take first word as brand, but filter out common non-brand words
        first_word = name_parts[0].strip(' ,.-')

        # Common non-brand words to exclude
        non_brand_words = {
            'купить', 'цена', 'отзывы', 'характеристики', 'описание',
            'новый', 'новинка', 'скидка', 'акция', 'распродажа',
            'buy', 'price', 'reviews', 'characteristics', 'description',
            'new', 'sale', 'discount'
        }

        if (first_word and
                len(first_word) > 1 and
                first_word.lower() not in non_brand_words and
                not first_word.isdigit() and
                not first_word.startswith(('http', '//', '{', '['))):
            return first_word

        # If first word doesn't work, try to find a brand-like word
        for word in name_parts:
            clean_word = word.strip(' ,.-')
            if (len(clean_word) > 1 and
                    clean_word[0].isupper() and
                    clean_word.lower() not in non_brand_words and
                    not clean_word.isdigit()):
                return clean_word

        return 'Unknown'

    def extract_from_html_elements(self, soup):
        """Extract products from HTML elements - most reliable method"""
        products = []

        # Modern Yandex Market selectors
        selectors = [
            '[data-zone-name="product"]',
            '[data-autotest-id="product-snippet"]',
            '.cia-cs',
            '.product-card',
            '[data-zone-name="gridItem"]',
        ]

        for selector in selectors:
            cards = soup.select(selector)
            if cards:
                print(f"  Found {len(cards)} elements with: {selector}")
                for card in cards:
                    product = self.parse_product_card(card)
                    if product and self.is_valid_product(product):
                        products.append(product)

        return products

    def parse_product_card(self, card):
        """Parse individual product card - focus on reliability"""
        try:
            # Name extraction - most important field
            name = None
            name_selectors = [
                '[data-zone-name="title"]',
                '[data-auto="snippet-title"]',
                'h3',
                '.product-title',
                '.cia-vs',
                'a[href*="/product/"]'
            ]

            for selector in name_selectors:
                elem = card.select_one(selector)
                if elem:
                    name = elem.get_text(strip=True)
                    if name and len(name) > 5 and not name.startswith(('{', '[', '<')):
                        break

            if not name:
                return None

            # Price extraction
            price = None
            price_selectors = [
                '[data-zone-name="price"]',
                '[data-auto="snippet-price-current"]',
                '[data-auto="price"]',
                '.price',
                '.cia-vs',
            ]

            for selector in price_selectors:
                elem = card.select_one(selector)
                if elem:
                    price_text = elem.get_text(strip=True)
                    # Extract numbers from price
                    price_match = re.search(r'(\d[\d\s]*)', price_text.replace(' ', ''))
                    if price_match:
                        try:
                            price = float(price_match.group(1).replace(' ', ''))
                            break
                        except ValueError:
                            continue

            # Image extraction
            image_url = None
            img_selectors = [
                'img[src*="avatars.mds.yandex.net"]',
                'img[data-auto="snippet-image"]',
                'img'
            ]

            for selector in img_selectors:
                img_elem = card.select_one(selector)
                if img_elem:
                    image_url = img_elem.get('src') or img_elem.get('data-src')
                    if image_url:
                        if image_url.startswith('//'):
                            image_url = 'https:' + image_url
                        break

            # Product URL extraction
            product_url = None
            link_selectors = [
                'a[href*="/product/"][data-auto="snippet-title"]',
                'a[href*="/product/"]',
                '[data-zone-name="title"] a',
                '[data-auto="snippet-title"] a'
            ]

            for selector in link_selectors:
                link_elem = card.select_one(selector)
                if link_elem and link_elem.get('href'):
                    href = link_elem['href']
                    if '/product/' in href:
                        product_url = urljoin(self.base_url, href)
                        if not product_url.startswith('http'):
                            product_url = urljoin(self.base_url, product_url)
                        break

            # Description extraction
            description = None
            desc_selectors = [
                '[data-zone-name="description"]',
                '[data-auto="snippet-description"]',
                '.product-description',
                '.description',
                '[data-baobab-name="description"]'
            ]

            for selector in desc_selectors:
                desc_elem = card.select_one(selector)
                if desc_elem:
                    description = desc_elem.get_text(strip=True)
                    if description and len(description) > 5:
                        break

            # If no description found, try to extract from other elements
            if not description:
                text_elements = card.find_all(['div', 'span', 'p'],
                                              string=lambda text: text and len(text.strip()) > 20 and len(text.strip()) < 200)
                for elem in text_elements:
                    text = elem.get_text(strip=True)
                    if (text and
                            not text.startswith(('₽', 'Р', 'Цена', 'Рейтинг')) and
                            not any(word in text.lower() for word in ['купить', 'цена', 'руб'])):
                        description = text
                        break

            # Brand extraction
            brand = None
            brand_selectors = [
                '[data-zone-name="brand"]',
                '[data-auto="snippet-brand"]',
                '.brand',
                '[data-baobab-name="brand"]'
            ]

            for selector in brand_selectors:
                brand_elem = card.select_one(selector)
                if brand_elem:
                    brand_text = brand_elem.get_text(strip=True)
                    if brand_text and len(brand_text) > 1:
                        brand = brand_text
                        break

            # Rating extraction
            rating = None
            review_count = None
            rating_elem = card.select_one('[data-auto="rating"], [aria-label*="рейтинг"]')
            if rating_elem:
                rating_text = rating_elem.get_text(strip=True)
                rating_match = re.search(r'(\d+\.\d+)', rating_text)
                if rating_match:
                    rating = float(rating_match.group(1))

            # Review count extraction
            review_elem = card.select_one('[data-auto="review-count"], [data-baobab-name="reviewCount"]')
            if review_elem:
                review_text = review_elem.get_text(strip=True)
                review_match = re.search(r'(\d+)', review_text)
                if review_match:
                    review_count = int(review_match.group(1))

            return {
                'name': name,
                'price': price,
                'currency': 'RUB',
                'rating': rating,
                'review_count': review_count,
                'description': description,
                'image_url': image_url,
                'product_url': product_url,
                'brand': brand if brand else self.extract_brand_from_name(name)
            }

        except Exception as e:
            print(f"  ⚠ Error parsing card: {e}")
            return None

    def extract_from_json_data_safe(self, soup):
        """Safe JSON data extraction with better filtering"""
        products = []

        scripts = soup.find_all('script', string=re.compile(r'window\.YA__CONFIG__|"products"|"items"'))

        for script in scripts:
            script_text = script.string
            if not script_text:
                continue

            # Look for JSON patterns
            patterns = [
                r'window\.YA__CONFIG__\s*=\s*({.*?});',
                r'"products"\s*:\s*(\[.*?\])',
                r'"items"\s*:\s*(\[.*?\])',
            ]

            for pattern in patterns:
                try:
                    matches = re.findall(pattern, script_text, re.DOTALL)
                    for match in matches:
                        data = json.loads(match)
                        found_products = self.parse_json_products_safe(data)
                        products.extend(found_products)
                except (json.JSONDecodeError, Exception):
                    continue

        return products

    def parse_json_products_safe(self, data):
        """Parse products from JSON structure with safety checks"""
        products = []

        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    product = self.create_product_from_json_safe(item)
                    if product and self.is_valid_product(product):
                        products.append(product)
        elif isinstance(data, dict):
            if self.looks_like_product_data(data):
                product = self.create_product_from_json_safe(data)
                if product and self.is_valid_product(product):
                    products.append(product)
            else:
                product_keys = ['products', 'items', 'offers', 'data']
                for key in product_keys:
                    if key in data and isinstance(data[key], list):
                        for item in data[key]:
                            if isinstance(item, dict):
                                product = self.create_product_from_json_safe(item)
                                if product and self.is_valid_product(product):
                                    products.append(product)

        return products

    def looks_like_product_data(self, data):
        """Check if JSON data looks like actual product data, not widget/config data"""
        if not isinstance(data, dict):
            return False

        product_fields = ['name', 'title', 'price', 'productName']
        has_product_fields = any(field in data for field in product_fields)

        widget_fields = ['widgets', 'config', 'settings', 'className', 'containerId']
        has_widget_fields = any(field in data for field in widget_fields)

        return has_product_fields and not has_widget_fields

    def create_product_from_json_safe(self, item):
        """Create product dict from JSON item with safety checks"""
        try:
            if not isinstance(item, dict):
                return None

            name = (item.get('name') or item.get('title') or
                    item.get('productName') or item.get('offerName'))

            if not name or isinstance(name, (dict, list)) or name.strip().startswith(('{', '[', '<')):
                return None

            price_data = item.get('price') or {}
            price = None
            if isinstance(price_data, dict):
                price = price_data.get('value') or price_data.get('current') or price_data.get('amount')
            else:
                price = price_data

            try:
                price = float(price) if price else None
            except (TypeError, ValueError):
                price = None

            image_url = (item.get('picture') or item.get('image') or
                         item.get('thumbnail') or item.get('imageUrl'))
            if image_url and isinstance(image_url, str):
                if image_url.startswith('//'):
                    image_url = 'https:' + image_url
            else:
                image_url = None

            product_url = item.get('url') or item.get('link')
            if product_url and isinstance(product_url, str):
                if not product_url.startswith('http'):
                    product_url = urljoin(self.base_url, product_url)
            else:
                product_url = None

            description = (item.get('description') or item.get('productDescription') or
                           item.get('shortDescription'))

            brand = item.get('brand') or item.get('vendor')
            if brand and (not isinstance(brand, str) or brand.strip().startswith(('{', '[', '<'))):
                brand = None

            rating = item.get('rating') or item.get('averageRating')
            try:
                rating = float(rating) if rating else None
            except (TypeError, ValueError):
                rating = None

            review_count = item.get('reviewCount') or item.get('opinionsCount')
            try:
                review_count = int(review_count) if review_count else None
            except (TypeError, ValueError):
                review_count = None

            return {
                'name': str(name).strip(),
                'price': price,
                'currency': 'RUB',
                'rating': rating,
                'review_count': review_count,
                'description': description,
                'image_url': image_url,
                'product_url': product_url,
                'brand': brand if brand else self.extract_brand_from_name(str(name))
            }

        except Exception as e:
            print(f"  ⚠ Error creating product from JSON: {e}")
            return None

    def extract_from_product_links(self, soup):
        """Fallback: extract products from product links"""
        products = []

        product_links = soup.find_all('a', href=re.compile(r'/product/'))

        for link in product_links:
            name = link.get_text(strip=True)
            if name and len(name) > 5 and not name.startswith(('{', '[', '<')):
                href = link.get('href')
                product_url = urljoin(self.base_url, href) if href else None

                description = None
                parent = link.parent
                if parent:
                    siblings = parent.find_all(['div', 'span', 'p'])
                    for sibling in siblings:
                        if sibling != link:
                            text = sibling.get_text(strip=True)
                            if (text and len(text) > 10 and len(text) < 200 and
                                    not text.startswith(('₽', 'Р', 'Цена'))):
                                description = text
                                break

                product = {
                    'name': name,
                    'product_url': product_url,
                    'price': None,
                    'currency': 'RUB',
                    'rating': None,
                    'review_count': None,
                    'description': description,
                    'image_url': None,
                    'brand': self.extract_brand_from_name(name)
                }

                if self.is_valid_product(product):
                    products.append(product)

        return products

    def add_category(self, name, url):
        """Add category to database"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute(
                'INSERT OR IGNORE INTO categories (name, url) VALUES (?, ?)',
                (name, url)
            )
            category_id = cursor.lastrowid

            if category_id == 0:
                cursor.execute('SELECT id FROM categories WHERE url = ?', (url,))
                result = cursor.fetchone()
                category_id = result[0] if result else None
                print(f"✓ Category already exists with ID: {category_id}")
            else:
                print(f"✓ Category added with ID: {category_id}")

            conn.commit()
            return category_id
        except sqlite3.Error as e:
            print(f"✗ Database error in add_category: {e}")
            return None
        finally:
            if 'conn' in locals():
                conn.close()

    def save_product(self, product_data, category_id):
        """Save product to database with additional validation"""
        if not product_data or not self.is_valid_product(product_data):
            return None

        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('''
                           INSERT OR IGNORE INTO products 
                (category_id, name, price, currency, brand, rating, review_count, description, product_url, image_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ''', (
                               category_id,
                               product_data.get('name'),
                               product_data.get('price'),
                               product_data.get('currency', 'RUB'),
                               product_data.get('brand'),
                               product_data.get('rating'),
                               product_data.get('review_count'),
                               product_data.get('description', ''),
                               product_data.get('product_url'),
                               product_data.get('image_url')
                           ))

            product_id = cursor.lastrowid
            conn.commit()

            if not product_data.get('product_url'):
                print(f"  ⚠ No product URL for: {product_data.get('name', 'Unknown')[:50]}")
            if not product_data.get('description'):
                print(f"  ⚠ No description for: {product_data.get('name', 'Unknown')[:50]}")

            return product_id
        except sqlite3.Error as e:
            print(f"✗ Database error saving product: {e}")
            return None
        finally:
            if 'conn' in locals():
                conn.close()

    def scrape_category(self, category_url, category_name, max_pages=2):
        """Scrape products from a category"""
        print(f"\n🎯 Scraping category: {category_name}")

        category_id = self.add_category(category_name, category_url)
        if not category_id:
            print("✗ Failed to add category to database")
            return

        page_num = 1
        products_scraped = 0

        while page_num <= max_pages:
            print(f"\n📄 Processing page {page_num}...")

            if page_num == 1:
                page_url = category_url
            else:
                page_url = f"{category_url}&page={page_num}"

            print(f"🔗 URL: {page_url}")
            soup = self.get_soup(page_url)

            if not soup:
                print("✗ Failed to fetch page")
                break

            products = self.extract_products_comprehensive(soup)

            if not products:
                print("⚠ No products found on this page")
                with open(f'no_products_page_{page_num}.html', 'w', encoding='utf-8') as f:
                    f.write(soup.prettify())
                print("💾 Saved page HTML for inspection")

            saved_count = 0
            for product in products:
                product_id = self.save_product(product, category_id)
                if product_id:
                    saved_count += 1
                    products_scraped += 1
                    price_display = f"{product['price']} RUB" if product['price'] else "N/A"
                    brand_display = product.get('brand', 'Unknown')
                    url_status = "✓" if product.get('product_url') else "✗"
                    desc_status = "✓" if product.get('description') else "✗"
                    print(f"  {url_status}{desc_status} Saved: {product['name'][:50]}... - {price_display} - Brand: {brand_display}")
                else:
                    print(f"  ✗✗ Failed to save: {product['name'][:50]}...")

            print(f"📊 Page {page_num}: {saved_count}/{len(products)} products saved")
            print(f"   URLs: {sum(1 for p in products if p.get('product_url'))}/{len(products)}")
            print(f"   Descriptions: {sum(1 for p in products if p.get('description'))}/{len(products)}")

            if len(products) == 0 and page_num > 1:
                print("⏹ No more products found, stopping")
                break

            page_num += 1
            time.sleep(random.uniform(2, 4))

        print(f"\n✅ Finished scraping: {products_scraped} products from {category_name}")

    def close(self):
        """Clean up resources"""
        if self.driver:
            self.driver.quit()
            print("✓ Selenium WebDriver closed")

    def display_statistics(self):
        """Display basic statistics about scraped data"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('SELECT COUNT(*) FROM products')
            total_products = cursor.fetchone()[0]

            cursor.execute('''
                           SELECT c.name, COUNT(p.id)
                           FROM categories c
                                    LEFT JOIN products p ON c.id = p.category_id
                           GROUP BY c.name
                           ''')
            by_category = cursor.fetchall()

            cursor.execute('SELECT AVG(price) FROM products WHERE price IS NOT NULL')
            avg_price = cursor.fetchone()[0]

            # Check for empty fields
            cursor.execute('SELECT COUNT(*) FROM products WHERE product_url IS NULL OR product_url = ""')
            no_url_count = cursor.fetchone()[0]

            cursor.execute('SELECT COUNT(*) FROM products WHERE description IS NULL OR description = ""')
            no_desc_count = cursor.fetchone()[0]

            print("=" * 50)
            print("📈 SCRAPING STATISTICS")
            print("=" * 50)
            print(f"Total products: {total_products}")
            if avg_price:
                print(f"Average price: {avg_price:.2f} RUB")
            print(f"Products without URLs: {no_url_count} ({no_url_count/total_products*100:.1f}%)")
            print(f"Products without descriptions: {no_desc_count} ({no_desc_count/total_products*100:.1f}%)")
            print("\nProducts by category:")
            for category, count in by_category:
                print(f"  {category}: {count} products")

            conn.close()
        except sqlite3.Error as e:
            print(f"Error displaying statistics: {e}")

    def search_products(self, keyword):
        """Search products by keyword in the database"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT p.name, p.price, p.brand, p.rating, p.description, p.product_url, c.name as category
                           FROM products p
                                    JOIN categories c ON p.category_id = c.id
                           WHERE p.name LIKE ? OR p.description LIKE ? OR p.brand LIKE ?
                           ORDER BY p.rating DESC NULLS LAST
                           ''', (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'))

            results = cursor.fetchall()

            print(f"\n🔍 Found {len(results)} products matching '{keyword}':")
            print("-" * 80)
            for name, price, brand, rating, description, product_url, category in results:
                rating_display = f"{rating}/5" if rating else "No rating"
                price_display = f"{price} RUB" if price else "Price not available"
                desc_display = description[:100] + "..." if description and len(description) > 100 else description
                url_status = "✓" if product_url else "✗"
                desc_status = "✓" if description else "✗"

                print(f"• {name}")
                print(f"  {url_status}{desc_status} Brand: {brand} | Price: {price_display} | Rating: {rating_display} | Category: {category}")
                if description:
                    print(f"  Description: {desc_display}")
                if product_url:
                    print(f"  URL: {product_url}")
                print()

            conn.close()
        except sqlite3.Error as e:
            print(f"Error searching products: {e}")

    def get_products_by_price_range(self, min_price=0, max_price=100000):
        """Get products within a specific price range"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT p.name, p.price, p.brand, p.rating, p.description, p.product_url, c.name as category
                           FROM products p
                                    JOIN categories c ON p.category_id = c.id
                           WHERE p.price BETWEEN ? AND ?
                           ORDER BY p.price ASC
                           ''', (min_price, max_price))

            results = cursor.fetchall()

            print(f"\n💰 Found {len(results)} products between {min_price} and {max_price} RUB:")
            print("-" * 80)
            for name, price, brand, rating, description, product_url, category in results:
                rating_display = f"{rating}/5" if rating else "No rating"
                url_status = "✓" if product_url else "✗"
                desc_status = "✓" if description else "✗"

                print(f"• {name}")
                print(f"  {url_status}{desc_status} Brand: {brand} | Price: {price} RUB | Rating: {rating_display} | Category: {category}")
                if description:
                    print(f"  Description: {description[:100]}...")
                print()

            conn.close()
        except sqlite3.Error as e:
            print(f"Error getting products by price range: {e}")

    def get_top_rated_products(self, limit=10):
        """Get top rated products"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT p.name, p.price, p.brand, p.rating, p.review_count, p.description, p.product_url, c.name as category
                           FROM products p
                                    JOIN categories c ON p.category_id = c.id
                           WHERE p.rating IS NOT NULL
                           ORDER BY p.rating DESC
                               LIMIT ?
                           ''', (limit,))

            results = cursor.fetchall()

            print(f"\n🏆 Top {limit} rated products:")
            print("-" * 80)
            for i, (name, price, brand, rating, review_count, description, product_url, category) in enumerate(results, 1):
                price_display = f"{price} RUB" if price else "Price not available"
                reviews_display = f"{review_count} reviews" if review_count else "No reviews"
                url_status = "✓" if product_url else "✗"
                desc_status = "✓" if description else "✗"

                print(f"{i}. {name}")
                print(f"   {url_status}{desc_status} Brand: {brand} | Price: {price_display} | Rating: {rating}/5 | {reviews_display} | Category: {category}")
                if description:
                    print(f"   Description: {description[:100]}...")
                print()

            conn.close()
        except sqlite3.Error as e:
            print(f"Error getting top rated products: {e}")

    def export_data(self, output_file='products_export.csv'):
        """Export scraped data to CSV for analysis"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            cursor.execute('''
                           SELECT
                               c.name as category,
                               p.name as product_name,
                               p.price,
                               p.currency,
                               p.brand,
                               p.rating,
                               p.review_count,
                               p.description,
                               p.product_url,
                               p.image_url
                           FROM products p
                                    JOIN categories c ON p.category_id = c.id
                           ''')

            products = cursor.fetchall()

            with open(output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'Category', 'Product Name', 'Price', 'Currency', 'Brand',
                    'Rating', 'Review Count', 'Description', 'Product URL', 'Image URL'
                ])
                writer.writerows(products)

            conn.close()
            print(f"📤 Data exported to {output_file}")

            # Show export statistics
            total = len(products)
            with_urls = sum(1 for p in products if p[8])  # product_url is index 8
            with_descriptions = sum(1 for p in products if p[7])  # description is index 7
            print(f"📊 Export stats: {with_urls}/{total} with URLs, {with_descriptions}/{total} with descriptions")

        except Exception as e:
            print(f"Error exporting data: {e}")

    def backup_database(self, backup_name=None):
        """Create a backup of the database"""
        try:
            if not backup_name:
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                backup_name = f"yandex_market_backup_{timestamp}.db"

            conn = sqlite3.connect(self.db_name)
            backup_conn = sqlite3.connect(backup_name)

            conn.backup(backup_conn)

            conn.close()
            backup_conn.close()

            print(f"💾 Database backed up to: {backup_name}")
        except Exception as e:
            print(f"Error backing up database: {e}")

    def cleanup_database(self):
        """Clean up problematic records in the database"""
        try:
            conn = sqlite3.connect(self.db_name)
            cursor = conn.cursor()

            # Count problematic records before cleanup
            cursor.execute('''
                           SELECT COUNT(*) FROM products
                           WHERE brand LIKE '{%' OR brand LIKE '[%' OR LENGTH(brand) > 100
                           ''')
            problematic_count = cursor.fetchone()[0]

            print(f"Found {problematic_count} problematic records")

            if problematic_count > 0:
                # Update problematic brands to 'Unknown'
                cursor.execute('''
                               UPDATE products
                               SET brand = 'Unknown'
                               WHERE brand LIKE '{%' OR brand LIKE '[%' OR LENGTH(brand) > 100
                               ''')
                conn.commit()
                print(f"Cleaned up {problematic_count} problematic brand records")

            conn.close()
        except sqlite3.Error as e:
            print(f"Error cleaning up database: {e}")


def main():
    """Main function to run the Yandex Market Scraper application"""
    print("🛍️  Python Yandex Market Scraper - Alpha 1.0")
    print("=" * 50)
    print("Note: This is an alpha release. Some features may require optimization.")
    print("=" * 50)

    # Initialize scraper
    scraper = YandexMarketScraper()

    # Default category
    category_url = "https://market.yandex.ru/catalog--odezhda-obuv-i-aksessuary/54432/list?_redirectCount=1"
    category_name = "Clothing, Shoes & Accessories"

    try:
        while True:
            print("\n📋 Options:")
            print("1. Scrape category")
            print("2. Display statistics")
            print("3. Search products")
            print("4. Products by price range")
            print("5. Top rated products")
            print("6. Export to CSV")
            print("7. Backup database")
            print("8. Cleanup database (fix brands)")
            print("9. Exit")

            choice = input("\nEnter your choice (1-9): ").strip()

            if choice == '1':
                url = input(f"Enter category URL (default: {category_url}): ").strip()
                name = input(f"Enter category name (default: {category_name}): ").strip()
                pages = input("Enter max pages to scrape (default: 2): ").strip()

                if not url:
                    url = category_url
                if not name:
                    name = category_name
                if not pages:
                    pages = 2
                else:
                    pages = int(pages)

                scraper.scrape_category(url, name, max_pages=pages)

            elif choice == '2':
                scraper.display_statistics()

            elif choice == '3':
                keyword = input("Enter search keyword: ").strip()
                if keyword:
                    scraper.search_products(keyword)
                else:
                    print("Please enter a valid keyword")

            elif choice == '4':
                try:
                    min_price = float(input("Enter minimum price (default: 0): ") or 0)
                    max_price = float(input("Enter maximum price (default: 100000): ") or 100000)
                    scraper.get_products_by_price_range(min_price, max_price)
                except ValueError:
                    print("Please enter valid numbers for prices")

            elif choice == '5':
                try:
                    limit = int(input("Enter number of top products (default: 10): ") or 10)
                    scraper.get_top_rated_products(limit)
                except ValueError:
                    print("Please enter a valid number")

            elif choice == '6':
                filename = input("Enter CSV filename (default: products_export.csv): ").strip()
                if not filename:
                    filename = 'products_export.csv'
                scraper.export_data(filename)

            elif choice == '7':
                backup_name = input("Enter backup filename (optional): ").strip()
                if backup_name:
                    scraper.backup_database(backup_name)
                else:
                    scraper.backup_database()

            elif choice == '8':
                print("🧹 Cleaning up database...")
                scraper.cleanup_database()
                print("✅ Database cleanup completed")

            elif choice == '9':
                print("👋 Goodbye!")
                break

            else:
                print("❌ Invalid choice. Please try again.")
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
