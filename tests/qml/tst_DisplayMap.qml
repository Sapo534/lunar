import QtQuick
import QtTest

DisplayMap {
    id: map
    width: 660
    height: 208
    current: 0
    outputs: [
        { name: "Test-1", mode: "1920x1080@60.00Hz", x: 0, y: 0, scale: 1, transform: 0 },
        { name: "Test-2", mode: "1920x1080@60.00Hz", x: 1920, y: 0, scale: 1, transform: 0 }
    ]
    onSelected: index => current = index
    onMoved: (index, x, y) => {
        outputs = outputs.map((item, i) => i === index ? Object.assign({}, item, { x, y }) : item)
    }

    TestCase {
        name: "DisplayMap"
        when: windowShown

        function test_drop() {
            mouseDrag(map, 450, 60, 4, 100)
            compare(map.current, 1)
            compare(map.outputs[1].x, 1920)
            verify(map.outputs[1].y > 500)
            verify(!map.overlap)
            mouseDrag(map, 420, 138, -80, 0)
            verify(map.overlap)
        }
    }
}
