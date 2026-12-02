'use strict';

const SVGAnimator = (() => {
  class ProgressiveAnimator {
    constructor(svgElementId) {
      this.svg = document.getElementById(svgElementId);
      this.paths = [];
      this.currentIndex = 0;
      this.playing = false;
      this.speed = 1;
      this.timer = null;
    }

    load(steps) {
      this.stop();
      this.svg.innerHTML = '';
      this.paths = [];
      this.currentIndex = 0;
      this.svg.setAttribute('viewBox', '0 0 600 400');

      (steps || []).forEach((step, index) => {
        const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        group.setAttribute('class', 'tutorial-step');
        group.style.opacity = '0';

        const shape = step.shapes && step.shapes[0] ? String(step.shapes[0]).toLowerCase() : '';
        let path;
        if (shape.includes('circle') || shape.includes('sphere')) {
          path = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
          path.setAttribute('cx', String(300 + (index % 3 - 1) * 45));
          path.setAttribute('cy', '200');
          path.setAttribute('r', '85');
        } else if (shape.includes('box') || shape.includes('rectangle')) {
          path = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
          path.setAttribute('x', '210');
          path.setAttribute('y', '120');
          path.setAttribute('width', '180');
          path.setAttribute('height', '180');
        } else {
          path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
          path.setAttribute('d', 'M 120 300 C 170 80, 430 80, 480 300');
        }

        path.setAttribute('fill', 'none');
        path.setAttribute('stroke', '#333333');
        path.setAttribute('stroke-width', '5');
        path.setAttribute('stroke-linecap', 'round');
        path.setAttribute('stroke-linejoin', 'round');
        group.appendChild(path);
        this.svg.appendChild(group);
        this.paths.push({ group, path });
      });
    }

    play() {
      if (!this.paths.length || this.playing) return;
      this.playing = true;
      this._animateNext();
    }

    _animateNext() {
      if (!this.playing || this.currentIndex >= this.paths.length) {
        this.playing = false;
        return;
      }
      const item = this.paths[this.currentIndex];
      item.group.style.opacity = '1';
      const length = item.path.getTotalLength ? item.path.getTotalLength() : 500;
      item.path.style.strokeDasharray = String(length);
      item.path.style.strokeDashoffset = String(length);
      item.path.style.transition = 'none';
      void item.path.getBoundingClientRect();
      item.path.style.transition = `stroke-dashoffset ${900 / this.speed}ms ease`;
      item.path.style.strokeDashoffset = '0';

      this.currentIndex += 1;
      this.timer = setTimeout(() => this._animateNext(), 1000 / this.speed);
    }

    pause() {
      this.playing = false;
      if (this.timer) clearTimeout(this.timer);
    }

    stop() {
      this.pause();
      this.currentIndex = 0;
      this.paths.forEach(item => {
        item.group.style.opacity = '0';
        item.path.style.strokeDashoffset = '';
      });
    }

    setSpeed(speed) { this.speed = Math.max(0.25, Number(speed) || 1); }

    getProgress() {
      return { current: this.currentIndex, total: this.paths.length };
    }
  }

  return { ProgressiveAnimator };
})();
