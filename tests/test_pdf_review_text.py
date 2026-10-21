from scripts.pdf_review_text import column_lines,select_lines
import pytest

class Page:
    def get_text(self,mode):
        def line(text,x,y,top):
            return {'bbox':[x,top,x+100,y+5],'spans':[{'text':text,'origin':[x,y]}]}
        return {'blocks':[{'lines':[line('2. math symbols',56,120,60),line('1. first question',56,90,80),
                                    line('table value',500,95,80),line(' continuation',80,140,80)]}]}


def test_math_font_bounding_boxes_cannot_reorder_question_lines():
    lines=column_lines(Page(),1,50,83)
    assert [r['text'] for r in lines]==['1. first question','2. math symbols','continuation']
    assert [r['text'] for r in select_lines(lines,(1,110),(1,150))]==['2. math symbols','continuation']
    with pytest.raises(ValueError):select_lines(lines,(2,100),(1,100))
