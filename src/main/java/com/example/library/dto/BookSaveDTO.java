package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.DecimalMin;
import javax.validation.constraints.NotBlank;
import java.math.BigDecimal;

@Data
public class BookSaveDTO {
    private String isbn;
    @NotBlank(message = "书名不能为空")
    private String title;
    @NotBlank(message = "作者不能为空")
    private String author;
    private String publisher;
    @NotBlank(message = "分类不能为空")
    private String category;
    private Integer publishYear;
    /** 书价（元），可选；用于计算超期占用费封顶 */
    @DecimalMin(value = "0.00", message = "书价不能为负数")
    private BigDecimal price;
    private String location;
    private String summary;
    private Integer status;
}
