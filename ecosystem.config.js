module.exports = {
  apps: [
    {
      name: 'fb_bot',
      script: './fb_bot/scripts/run_gunicorn.sh',
      cwd: '/home/andre/CKBOOKING',
      interpreter: 'bash',
      env: {
        FB_BOT_PORT: 5001,
        VENV_PYTHON: '/home/andre/venv/bin/python3',
      }
    },
    {
      name: 'apula_web',
      script: 'node',
      args: 'dist/index.js',
      cwd: '/home/andre/Apula-Completed/apps/APULA-Main-Page',
      env: {
        PORT: 5010,
        NODE_ENV: 'production',
        MONGODB_URI: 'mongodb+srv://cktransientinn_db_user:n7pSGJTaH3QPCgBg@cluster0.33igprs.mongodb.net/?appName=Cluster0',
        SESSION_SECRET: 'asdkj981u23ahjsdklaj901283jhsdjfhaskdhf87623kjhgakjsd',
        FORCE_LOCAL_MODE: 'false'
      }
    },
    {
      name: 'tg_bot',
      script: './fb_bot/refactored-group-bot-enhanced.py',
      cwd: '/home/andre/CKBOOKING',
      interpreter: '/home/andre/venv/bin/python3',
      env: {
        PYTHONUNBUFFERED: "1"
      }
    }
  ]
};
