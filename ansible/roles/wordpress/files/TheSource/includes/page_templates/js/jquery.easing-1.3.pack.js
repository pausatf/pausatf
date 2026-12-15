/*
 * jQuery Easing v1.3 - http://gsgd.co.uk/sandbox/jquery/easing/
 *
 * Uses the built in easing capabilities added In jQuery 1.1
 * to offer multiple easing options
 *
 * TERMS OF USE - jQuery Easing
 *
 * Open source under the BSD License.
 *
 * Copyright © 2008 George McGinley Smith
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without modification,
 * are permitted provided that the following conditions are met:
 *
 * Redistributions of source code must retain the above copyright notice, this list of
 * conditions and the following disclaimer.
 * Redistributions in binary form must reproduce the above copyright notice, this list
 * of conditions and the following disclaimer in the documentation and/or other materials
 * provided with the distribution.
 *
 * Neither the name of the author nor the names of contributors may be used to endorse
 * or promote products derived from this software without specific prior written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY
 * EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
 * MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 *  COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
 *  EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
 *  GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED
 * AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
 *  NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
 * OF THE POSSIBILITY OF SUCH DAMAGE.
 *
*/

// Keep the original jQuery easing API and asset URL without a runtime unpacker.
(function (easing) {
	'use strict';

	easing.jswing = easing.swing;
	easing.def = 'easeOutQuad';
	easing.swing = function (x, time, start, change, duration) {
		return easing[easing.def](x, time, start, change, duration);
	};

	// Each curve maps normalized time to progress. Reflect it for the return leg.
	function register(name, curve) {
		easing['easeIn' + name] = function (x, time, start, change, duration, overshoot) {
			return start + change * curve(time / duration, overshoot, false);
		};
		easing['easeOut' + name] = function (x, time, start, change, duration, overshoot) {
			return start + change * (1 - curve(1 - time / duration, overshoot, false));
		};
		easing['easeInOut' + name] = function (x, time, start, change, duration, overshoot) {
			const phase = 2 * time / duration;
			const progress = phase < 1
				? curve(phase, overshoot, true) / 2
				: 1 - curve(2 - phase, overshoot, true) / 2;
			return start + change * progress;
		};
	}

	['Quad', 'Cubic', 'Quart', 'Quint'].forEach(function (name, index) {
		register(name, t => t ** (index + 2));
	});
	register('Sine', t => 1 - Math.cos(t * Math.PI / 2));
	register('Expo', t => t === 0 ? 0 : 2 ** (10 * (t - 1)));
	register('Circ', t => 1 - Math.sqrt(1 - t * t));
	register('Back', function (t, overshoot, combined) {
		const amount = (overshoot ?? 1.70158) * (combined ? 1.525 : 1);
		return t * t * ((amount + 1) * t - amount);
	});
	register('Elastic', function (t, _overshoot, combined) {
		if (t === 0 || t === 1) {
			return t;
		}
		const period = combined ? 0.45 : 0.3;
		return 2 ** (10 * (t - 1)) * Math.cos((t - 1) * 2 * Math.PI / period);
	});
	register('Bounce', function (t) {
		const u = 1 - t;
		if (u < 1 / 2.75) {
			return 1 - 7.5625 * u * u;
		}
		if (u < 2 / 2.75) {
			return 0.25 - 7.5625 * (u - 1.5 / 2.75) ** 2;
		}
		if (u < 2.5 / 2.75) {
			return 0.0625 - 7.5625 * (u - 2.25 / 2.75) ** 2;
		}
		return 0.015625 - 7.5625 * (u - 2.625 / 2.75) ** 2;
	});
})(jQuery.easing);

/*
 *
 * TERMS OF USE - EASING EQUATIONS
 *
 * Open source under the BSD License.
 *
 * Copyright © 2001 Robert Penner
 * All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without modification,
 * are permitted provided that the following conditions are met:
 *
 * Redistributions of source code must retain the above copyright notice, this list of
 * conditions and the following disclaimer.
 * Redistributions in binary form must reproduce the above copyright notice, this list
 * of conditions and the following disclaimer in the documentation and/or other materials
 * provided with the distribution.
 *
 * Neither the name of the author nor the names of contributors may be used to endorse
 * or promote products derived from this software without specific prior written permission.
 *
 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY
 * EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
 * MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
 *  COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL,
 *  EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
 *  GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED
 * AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
 *  NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
 * OF THE POSSIBILITY OF SUCH DAMAGE.
 *
 */
