import aiohttp
import asyncio
import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
import urllib.parse
import time

# Bot configuration
BOT_TOKEN = "8204336716:AAENVL-Pw-iuPFPGoVxoMan0bzuiznl92vc"

# Allowed APIs - ONLY ADD ENDPOINTS YOU OWN OR HAVE PERMISSION TO TEST
ALLOWED_APIS = [
    {
        "name": "Test API 1",
        "endpoint_template": "https://your-own-api.com/test?phone={PHONE}",
        "method": "GET",
        "headers": {
            "User-Agent": "TelegramBotTester/1.0"
        }
    }
]

# Setup logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

class APITesterBot:
    def __init__(self):
        self.active_tests = {}
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Send welcome message when command /start is issued."""
        user = update.effective_user
        welcome_text = f"""
🤖 **API Tester Bot**

Hello {user.mention_html()}!

I can help you test API endpoints safely.

**Available Commands:**
/start - Show this welcome message
/apis - List available APIs
/test <phone> <minutes> - Start API test
/stop - Stop current test
/stats - Show test statistics

**Important Notes:**
- Only test APIs you own or have permission to test
- Use responsibly
- Maximum 10 minutes per test
        """
        await update.message.reply_html(welcome_text)
    
    async def list_apis(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List all available APIs."""
        if not ALLOWED_APIS:
            await update.message.reply_text("❌ No APIs configured.")
            return
        
        api_list = "📋 **Available APIs:**\n\n"
        for i, api in enumerate(ALLOWED_APIS, 1):
            api_list += f"{i}. {api['name']}\n"
            api_list += f"   Method: {api['method']}\n"
            api_list += f"   Endpoint: {api['endpoint_template']}\n\n"
        
        await update.message.reply_text(api_list)
    
    async def start_test(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Start API testing."""
        user_id = update.effective_user.id
        
        # Check if user already has active test
        if user_id in self.active_tests:
            await update.message.reply_text("❌ You already have an active test. Use /stop to stop it first.")
            return
        
        # Validate arguments
        if len(context.args) < 2:
            await update.message.reply_text(
                "❌ Usage: /test <phone_number> <minutes>\n"
                "Example: /test 1234567890 2"
            )
            return
        
        phone = context.args[0]
        try:
            minutes = float(context.args[1])
            if minutes > 10:  # Safety limit
                await update.message.reply_text("❌ Maximum test duration is 10 minutes.")
                return
        except ValueError:
            await update.message.reply_text("❌ Please enter valid minutes (e.g., 2.5)")
            return
        
        # Validate phone number (basic check)
        if not phone.isdigit() or len(phone) < 10:
            await update.message.reply_text("❌ Please enter a valid phone number (digits only, min 10 characters)")
            return
        
        # Start test
        await update.message.reply_text(
            f"🚀 Starting test...\n"
            f"📞 Phone: {phone}\n"
            f"⏰ Duration: {minutes} minutes\n"
            f"🔗 APIs: {len(ALLOWED_APIS)}"
        )
        
        # Create test task
        test_task = asyncio.create_task(
            self.run_api_test(update, context, user_id, phone, minutes)
        )
        self.active_tests[user_id] = {
            'task': test_task,
            'start_time': time.time(),
            'phone': phone,
            'duration': minutes
        }
    
    async def run_api_test(self, update: Update, context: ContextTypes.DEFAULT_TYPE, 
                          user_id: int, phone: str, minutes: float):
        """Run the actual API test."""
        duration_secs = int(minutes * 60)
        end_time = time.time() + duration_secs
        sent_requests = 0
        successful_requests = 0
        
        try:
            async with aiohttp.ClientSession() as session:
                start_message = await update.message.reply_text(
                    f"⏳ Test started! Running for {minutes} minutes..."
                )
                
                while time.time() < end_time and user_id in self.active_tests:
                    for api in ALLOWED_APIS:
                        if time.time() >= end_time or user_id not in self.active_tests:
                            break
                            
                        try:
                            result = await self.send_single_request(session, api, phone)
                            sent_requests += 1
                            if result:
                                successful_requests += 1
                        except Exception as e:
                            logger.error(f"Request failed: {e}")
                        
                        # Small delay between requests
                        await asyncio.sleep(1)
                
                # Send final statistics
                success_rate = (successful_requests / sent_requests * 100) if sent_requests > 0 else 0
                stats_message = (
                    f"✅ Test completed!\n\n"
                    f"📊 Statistics:\n"
                    f"• Total requests: {sent_requests}\n"
                    f"• Successful: {successful_requests}\n"
                    f"• Success rate: {success_rate:.1f}%"
                )
                await start_message.edit_text(stats_message)
                
        except Exception as e:
            logger.error(f"Test error: {e}")
            await update.message.reply_text(f"❌ Test error: {str(e)}")
        finally:
            # Cleanup
            if user_id in self.active_tests:
                del self.active_tests[user_id]
    
    async def send_single_request(self, session: aiohttp.ClientSession, api: dict, phone: str):
        """Send a single API request."""
        endpoint = api["endpoint_template"].replace("{PHONE}", urllib.parse.quote_plus(phone))
        method = api.get("method", "GET")
        headers = api.get("headers", {})
        
        try:
            if method.upper() == "GET":
                async with session.get(endpoint, headers=headers, timeout=30) as response:
                    return response.status == 200
            else:
                logger.warning(f"Unsupported method: {method}")
                return False
        except Exception as e:
            logger.error(f"Request to {endpoint} failed: {e}")
            return False
    
    async def stop_test(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Stop current test."""
        user_id = update.effective_user.id
        
        if user_id not in self.active_tests:
            await update.message.reply_text("❌ No active test found.")
            return
        
        test_info = self.active_tests[user_id]
        test_info['task'].cancel()
        del self.active_tests[user_id]
        
        await update.message.reply_text(
            f"🛑 Test stopped!\n"
            f"📞 Phone: {test_info['phone']}\n"
            f"⏰ Ran for: {int(time.time() - test_info['start_time'])} seconds"
        )
    
    async def show_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Show bot statistics."""
        stats_text = (
            f"📊 **Bot Statistics**\n\n"
            f"• Active tests: {len(self.active_tests)}\n"
            f"• Configured APIs: {len(ALLOWED_APIS)}\n"
            f"• Max test duration: 10 minutes\n"
            f"• Rate limiting: 1 request/second per API"
        )
        await update.message.reply_text(stats_text)
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle regular messages."""
        await update.message.reply_text(
            "🤖 Use /start to see available commands or /help for assistance."
        )

def main():
    """Start the bot."""
    # Create bot instance
    bot = APITesterBot()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("apis", bot.list_apis))
    application.add_handler(CommandHandler("test", bot.start_test))
    application.add_handler(CommandHandler("stop", bot.stop_test))
    application.add_handler(CommandHandler("stats", bot.show_stats))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.handle_message))
    
    # Start bot
    print("🤖 Bot is running...")
    application.run_polling()

if __name__ == "__main__":
    main()