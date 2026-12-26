let selectedBet = 100;
let soundEnabled = true;
let isSpinning = false;

const symbols = ['🍒', '💎', '⭐', '7️⃣', '🔔', '🍀'];

// Initialize bet buttons
document.querySelectorAll('.bet-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        if (isSpinning) return;
        
        document.querySelectorAll('.bet-btn').forEach(b => b.classList.remove('selected'));
        btn.classList.add('selected');
        selectedBet = parseInt(btn.dataset.bet);
        document.getElementById('selectedBet').textContent = `${selectedBet} BLZ`;
    });
});

// Initialize sound button
document.getElementById('soundBtn').addEventListener('click', () => {
    soundEnabled = !soundEnabled;
    document.getElementById('soundBtn').textContent = soundEnabled ? '🔊 Sound ON' : '🔇 Sound OFF';
});

// Spin button
document.getElementById('spinBtn').addEventListener('click', spin);

async function spin() {
    if (isSpinning) return;
    
    const balanceElement = document.getElementById('balance');
    const currentBalance = parseInt(balanceElement.textContent);
    
    if (currentBalance < selectedBet) {
        showResult('❌ Insufficient balance!', 'lose');
        return;
    }
    
    isSpinning = true;
    document.getElementById('spinBtn').disabled = true;
    document.getElementById('resultMessage').textContent = '';
    document.getElementById('resultMessage').className = 'result-message';
    
    // Start spinning animation
    const reels = [
        document_id('reel1'),
        document_id('reel2'),
        document_id('reel3')
    ];
    
    reels.forEach(reel => reel.classList.add('spinning'));
    
    if (soundEnabled) playSound('spin');
    
    // Call API
    try {
        const response = await fetch('/casino/api/spin', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                user: USER_ID,
                bet: selectedBet
            })
        });
        
        const data = await response.json();
        
        if (data.error) {
            showResult(`❌ ${data.error}`, 'lose');
            stopSpinning(reels);
            return;
        }
        
        // Animate reels stopping one by one
        for (let i = 0; i < 3; i++) {
            await new Promise(resolve => setTimeout(resolve, 500));
            reels[i].classList.remove('spinning');
            reels[i].textContent = data.result[i];
        }
        
        // Update balance
        balanceElement.textContent = `${data.new_balance} BLZ`;
        
        // Show result
        if (data.won) {
            showResult(`🎉 WIN ${data.winnings} BLZ!`, 'win');
            if (soundEnabled) playSound('win');
        } else {
            showResult('😢 Try again!', 'lose');
            if (soundEnabled) playSound('lose');
        }
        
    } catch (error) {
        console.error('Spin error:', error);
        showResult('❌ Connection error!', 'lose');
    }
    
    stopSpinning(reels);
}

function stopSpinning(reels) {
    reels.forEach(reel => reel.classList.remove('spinning'));
    isSpinning = false;
    document.getElementById('spinBtn').disabled = false;
}

function showResult(message, type) {
    const resultElement = document.getElementById('resultMessage');
    resultElement.textContent = message;
    resultElement.className = `result-message ${type}`;
}

function document_id(id) {
    return document.getElementById(id);
}

function playSound(type) {
    // Create audio context for sound effects
    const audioContext = new (window.AudioContext || window.webkitAudioContext)();
    
    const oscillator = audioContext.createOscillator();
    const gainNode = audioContext.createGain();
    
    oscillator.connect(gainNode);
    gainNode.connect(audioContext.destination);
    
    if (type === 'spin') {
        oscillator.frequency.setValueAtTime(200, audioContext.currentTime);
        oscillator.frequency.exponentialRampToValueAtTime(400, audioContext.currentTime + 0.1);
        gainNode.gain.setValueAtTime(0.1, audioContext.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.1);
        oscillator.start(audioContext.currentTime);
        oscillator.stop(audioContext.currentTime + 0.1);
    } else if (type === 'win') {
        oscillator.frequency.setValueAtTime(523.25, audioContext.currentTime); // C5
        oscillator.frequency.setValueAtTime(659.25, audioContext.currentTime + 0.1); // E5
        oscillator.frequency.setValueAtTime(783.99, audioContext.currentTime + 0.2); // G5
        gainNode.gain.setValueAtTime(0.2, audioContext.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.4);
        oscillator.start(audioContext.currentTime);
        oscillator.stop(audioContext.currentTime + 0.4);
    } else if (type === 'lose') {
        oscillator.frequency.setValueAtTime(200, audioContext.currentTime);
        oscillator.frequency.exponentialRampToValueAtTime(100, audioContext.currentTime + 0.2);
        gainNode.gain.setValueAtTime(0.1, audioContext.currentTime);
        gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.2);
        oscillator.start(audioContext.currentTime);
        oscillator.stop(audioContext.currentTime + 0.2);
    }
}

// Update balance periodically
async function updateBalance() {
    try {
        const response = await fetch(`/casino/api/balance?user=${USER_ID}`);
        const data = await response.json();
        
        if (data.error) {
            console.error('Balance update error:', data.error);
            return;
        }
        
        document.getElementById('balance').textContent = `${data.balance} BLZ`;
    } catch (error) {
        console.error('Balance fetch error:', error);
    }
}

// Update balance every 10 seconds
setInterval(updateBalance, 10000);
